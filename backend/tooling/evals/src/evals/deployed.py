"""The deployed system: the public API as `evals-adjuster`, and two things beside it.

Those are the sweeper, which only a machine may start, and the Redacted Copies, which
no API shows on purpose.
"""

import json
import threading
import time
from http import HTTPMethod, HTTPStatus
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import boto3
import urllib3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, ValidationError

from contracts.claims_handling.api import (
    ClaimDetail,
    ClaimSummary,
    OpenClaimByUploadRequest,
    OpenedClaim,
    Problem,
)
from evals.collect import SiteBusyError, SiteError
from evals.recording import Submission

if TYPE_CHECKING:
    from uuid import UUID

    from types_boto3_cognito_idp import CognitoIdentityProviderClient
    from types_boto3_lambda import LambdaClient

    from contracts.claims_handling.api import SubmitReviewRequest, UploadGrant

# Where claims-handling's redaction step writes. Tooling can't import a context, so a
# test compares this with the stack's own list.
REDACTED_PREFIX = "redacted/"
_PROJECT = "aip-c01-capstone"
_USER = "evals-adjuster"
# The token is good for an hour.
_TOKEN_S = 1800
# The sweeper may take five minutes.
_SWEEP_S = 330
_BUSY = frozenset(
    {
        HTTPStatus.TOO_MANY_REQUESTS,
        HTTPStatus.SERVICE_UNAVAILABLE,
        HTTPStatus.GATEWAY_TIMEOUT,
    }
)


class _Swept(BaseModel):
    removed: int


class DeployedSite:
    """One environment, found through its SSM parameters.

    Raises:
        SiteError: a parameter is missing, or AWS refused to give it.
    """

    def __init__(
        self, environment: str, *, sweeper: LambdaClient | None = None
    ) -> None:
        """Look the environment up; nothing is signed in or changed yet."""
        session = boto3.session.Session()
        self._ssm = session.client("ssm")
        self._cognito: CognitoIdentityProviderClient = session.client("cognito-idp")
        self._s3 = session.client("s3")
        # A second try would sweep while the first one still does.
        self._lambda = sweeper or session.client(
            "lambda",
            config=Config(read_timeout=_SWEEP_S, retries={"total_max_attempts": 1}),
        )
        self._environment = environment
        self._api = f"{self._parameter('web/site-url')}/api"
        upload_host = urlsplit(self._parameter("claims-handling/upload-origin"))
        self._bucket = (upload_host.hostname or "").partition(".")[0]
        self._pool_id = self._parameter("foundation/user-pool-id")
        self._client_id = self._parameter("foundation/machine-client-id")
        self._http = urllib3.PoolManager(
            maxsize=4, retries=False, timeout=urllib3.Timeout(total=40)
        )
        self._signing_in = threading.Lock()
        self._token = ""
        self._token_until = 0.0

    def sweep(self) -> int:
        """Remove every Claim of the evals user, whatever its age."""
        name = f"{_PROJECT}-{self._environment}-claims-handling-sweeper"
        try:
            answer = self._lambda.invoke(
                FunctionName=name, Payload=json.dumps({"owner": _USER})
            )
            content = answer["Payload"].read()
        except (BotoCoreError, ClientError) as error:
            message = f"the sweeper couldn't be started: {_reason(error)}"
            raise SiteError(message) from error
        if "FunctionError" in answer:
            message = "the sweeper failed; its log says why"
            raise SiteError(message)
        return _parse(_Swept, content).removed

    def open_claim(self, idempotency_key: str) -> OpenedClaim:
        """Open a Claim by upload, or get the one this key opened."""
        return self._ask(
            OpenedClaim,
            HTTPMethod.POST,
            "/claims",
            body=OpenClaimByUploadRequest(opened_by="upload"),
            headers={"Idempotency-Key": idempotency_key},
        )

    def upload(self, grant: UploadGrant, content: bytes) -> None:
        """Send the document straight to the bucket, as a browser does."""
        # S3 ignores every field after the file.
        form = {**grant.fields, "file": ("claim.pdf", content, "application/pdf")}
        try:
            answer = self._http.request("POST", grant.url, fields=form)
        except urllib3.exceptions.HTTPError as error:
            raise _unreachable(error, "the bucket") from error
        if answer.status != HTTPStatus.NO_CONTENT:
            raise _unexpected(answer.status, "the bucket")

    def claim(self, claim_id: UUID) -> ClaimDetail:
        """The Claim as it is now."""
        return self._ask(ClaimDetail, HTTPMethod.GET, f"/claims/{claim_id}")

    def submit_review(self, claim_id: UUID, review: SubmitReviewRequest) -> Submission:
        """Submit the Review; a refusal is an answer, not an error."""
        answer = self._send(HTTPMethod.POST, f"/claims/{claim_id}/review", body=review)
        if answer.status == HTTPStatus.OK:
            state = _parse(ClaimSummary, answer.data).state
            return Submission(status=answer.status, state=state)
        if answer.status in {HTTPStatus.CONFLICT, HTTPStatus.UNPROCESSABLE_ENTITY}:
            errors = _parse(Problem, answer.data).errors
            return Submission(status=answer.status, errors=tuple(errors))
        raise _unexpected(answer.status, "the API")

    def redacted_copy(self, claim_id: UUID, upload_id: UUID) -> str | None:
        """The Redacted Copy's text, or None when there is none."""
        key = f"{REDACTED_PREFIX}{claim_id}/{upload_id}.txt"
        try:
            copy = self._s3.get_object(Bucket=self._bucket, Key=key)
            return copy["Body"].read().decode()
        except ClientError as error:
            # S3 only says that an object doesn't exist to those who may list them.
            if error.response["Error"].get("Code") in {"NoSuchKey", "AccessDenied"}:
                return None
            message = f"the redacted copy can't be read: {_reason(error)}"
            raise SiteError(message) from error
        except BotoCoreError as error:
            raise _unreachable(error, "the bucket") from error

    def _parameter(self, key: str) -> str:
        name = f"/{_PROJECT}/{self._environment}/{key}"
        try:
            found = self._ssm.get_parameter(Name=name, WithDecryption=True)
        except (BotoCoreError, ClientError) as error:
            message = f"{name} can't be read: {_reason(error)}"
            raise SiteError(message) from error
        return found["Parameter"].get("Value", "")

    def _authorization(self) -> str:
        with self._signing_in:
            if time.monotonic() < self._token_until:
                return self._token
            password = self._parameter("evals/adjuster-password")
            try:
                answer = self._cognito.admin_initiate_auth(
                    UserPoolId=self._pool_id,
                    ClientId=self._client_id,
                    AuthFlow="ADMIN_USER_PASSWORD_AUTH",
                    AuthParameters={"USERNAME": _USER, "PASSWORD": password},
                )
            except (BotoCoreError, ClientError) as error:
                message = f"{_USER} can't sign in: {_reason(error)}"
                raise SiteError(message) from error
            self._token = answer.get("AuthenticationResult", {}).get("IdToken", "")
            self._token_until = time.monotonic() + _TOKEN_S
            return self._token

    def _ask[Answer: BaseModel](
        self,
        kind: type[Answer],
        method: HTTPMethod,
        path: str,
        *,
        body: BaseModel | None = None,
        headers: dict[str, str] | None = None,
    ) -> Answer:
        answer = self._send(method, path, body=body, headers=headers)
        if answer.status not in {HTTPStatus.OK, HTTPStatus.CREATED}:
            raise _unexpected(answer.status, "the API")
        return _parse(kind, answer.data)

    def _send(
        self,
        method: HTTPMethod,
        path: str,
        *,
        body: BaseModel | None = None,
        headers: dict[str, str] | None = None,
    ) -> urllib3.BaseHTTPResponse:
        try:
            answer = self._http.request(
                method,
                f"{self._api}{path}",
                body=None if body is None else body.model_dump_json(),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": self._authorization(),
                    **(headers or {}),
                },
            )
        except urllib3.exceptions.HTTPError as error:
            raise _unreachable(error, "the API") from error
        if answer.status in _BUSY:
            raise _unexpected(answer.status, "the API")
        return answer


def _reason(error: BotoCoreError | ClientError) -> str:
    # AWS's own text may name the account, and CI publishes the recordings.
    if isinstance(error, ClientError):
        return error.response["Error"].get("Code", "unknown")
    return type(error).__name__


def _unexpected(status: int, who: str) -> SiteError:
    # Only the status: the body may repeat what was sent.
    message = f"{who} answered {status}"
    return SiteBusyError(message) if status in _BUSY else SiteError(message)


def _unreachable(error: Exception, who: str) -> SiteBusyError:
    return SiteBusyError(f"{who} can't be reached ({type(error).__name__})")


def _parse[Answer: BaseModel](kind: type[Answer], content: bytes) -> Answer:
    try:
        return kind.model_validate_json(content)
    except ValidationError as error:
        # Pydantic's own text quotes the values.
        message = f"an answer isn't a {kind.__name__}: {error.error_count()} errors"
        raise SiteError(message) from error
