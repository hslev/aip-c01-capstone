"""How the evals user reaches the deployed system: AWS on moto, HTTP on loopback."""

import io
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast, override
from uuid import UUID

import boto3
import pytest

from contracts.claims_handling.api import SubmitReviewRequest, UploadGrant
from evals.collect import SiteBusyError, SiteError
from evals.deployed import REDACTED_PREFIX, DeployedSite
from evals.recording import Submission

from .recorded_run import NOW, case_of, perfect_detail

if TYPE_CHECKING:
    from collections.abc import Iterator

    from types_boto3_lambda import LambdaClient

_CLAIM, _UPLOAD = UUID(int=1), UUID(int=2)
# For a user on moto. Made up here, so that no scanner takes it for a real one.
_PASSWORD = f"{secrets.token_urlsafe(16)}aA1-"


class _Web:
    """The site and the bucket's upload address: answers as told, and remembers."""

    def __init__(self) -> None:
        self.answers: list[tuple[int, object]] = []
        self.requests: list[tuple[str, str, dict[str, str], bytes]] = []
        web = self

        class _Handler(BaseHTTPRequestHandler):
            def _answer(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                web.requests.append((self.command, self.path, dict(self.headers), body))
                status, content = web.answers.pop(0)
                self.send_response(status)
                sent = b"" if content is None else json.dumps(content).encode()
                if content is not None:
                    self.send_header("Content-Length", str(len(sent)))
                self.end_headers()
                self.wfile.write(sent)

            do_GET = do_POST = _answer  # noqa: N815 -- http.server's names (expires 2027-12-31)

            @override
            def log_message(self, format: str, *args: object) -> None:
                """Keep the test output clean."""

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def web() -> Iterator[_Web]:
    """Listens until the test ends."""
    web = _Web()
    thread = threading.Thread(target=web.server.serve_forever, daemon=True)
    thread.start()
    yield web
    web.server.shutdown()
    web.server.server_close()
    thread.join()


class _Sweeper:
    """The Lambda service, as far as an Eval Run needs it."""

    def __init__(self, payload: object, **more: str) -> None:
        self.calls: list[dict[str, str]] = []
        self._answer = {"Payload": io.BytesIO(json.dumps(payload).encode()), **more}

    def invoke(self, **call: str) -> dict[str, Any]:
        self.calls.append(call)
        return self._answer


@pytest.fixture
def environment(moto: str, web: _Web) -> str:
    """The parameters, the user and the bucket that the applied stacks leave."""
    assert moto
    session = boto3.session.Session()
    cognito, ssm = session.client("cognito-idp"), session.client("ssm")
    pool_id = cognito.create_user_pool(PoolName="staff")["UserPool"].get("Id", "")
    client = cognito.create_user_pool_client(
        UserPoolId=pool_id,
        ClientName="machine",
        ExplicitAuthFlows=["ALLOW_ADMIN_USER_PASSWORD_AUTH"],
    )["UserPoolClient"]
    cognito.admin_create_user(UserPoolId=pool_id, Username="evals-adjuster")
    cognito.admin_set_user_password(
        UserPoolId=pool_id,
        Username="evals-adjuster",
        Password=_PASSWORD,
        Permanent=True,
    )
    session.client("s3").create_bucket(Bucket="intake")
    for key, value in {
        "web/site-url": web.url,
        "claims-handling/upload-origin": "https://intake.s3.us-east-1.amazonaws.com",
        "foundation/user-pool-id": pool_id,
        "foundation/machine-client-id": client.get("ClientId", ""),
        "evals/adjuster-password": _PASSWORD,
    }.items():
        ssm.put_parameter(
            Name=f"/aip-c01-capstone/dev/{key}", Value=value, Type="SecureString"
        )
    return "dev"


def _site(environment: str, sweeper: _Sweeper | None = None) -> DeployedSite:
    lambda_client = cast("LambdaClient", sweeper or _Sweeper({"removed": 0}))
    return DeployedSite(environment, sweeper=lambda_client)


def test_a_claim_is_opened_and_read_as_the_evals_user(
    environment: str, web: _Web
) -> None:
    """Through the site's own address, with one sign-in for both."""
    detail = perfect_detail(case_of("pol-001")).model_dump(mode="json")
    web.answers = [(201, {**detail, "upload": None}), (200, detail)]
    site = _site(environment)

    opened = site.open_claim("run-of-today:pol-001")
    claim = site.claim(opened.claim_id)

    assert claim == perfect_detail(case_of("pol-001"))
    (first, second) = web.requests
    assert (first[0], first[1], json.loads(first[3])) == (
        "POST",
        "/api/claims",
        {"opened_by": "upload"},
    )
    assert first[2]["Idempotency-Key"] == "run-of-today:pol-001"
    assert second[:2] == ("GET", f"/api/claims/{claim.claim_id}")
    # A JWT as it is: the gateway takes no `Bearer`.
    assert first[2]["Authorization"].startswith("ey")
    assert first[2]["Authorization"] == second[2]["Authorization"]


def test_the_document_goes_to_the_bucket_as_the_last_part(
    environment: str, web: _Web
) -> None:
    """S3 doesn't look at what comes after the file. No token leaves the site."""
    web.answers = [(204, None)]
    grant = UploadGrant(
        upload_id=_UPLOAD,
        url=f"{web.url}/bucket",
        fields={"policy": "signed", "key": "proof.pdf"},
        expires_at=NOW,
    )

    _site(environment).upload(grant, b"%PDF the document")

    (_, path, headers, body) = web.requests[0]
    assert path == "/bucket"
    assert "Authorization" not in headers
    assert body.index(b"signed") < body.index(b'name="file"')
    assert b"%PDF the document" in body


def test_a_refused_review_is_an_answer(environment: str, web: _Web) -> None:
    """The gate checks which fields it names."""
    problem = {
        "type": "InvalidInput",
        "title": "Invalid input",
        "status": 422,
        "detail": "1 field isn't reviewed yet",
        "errors": [{"path": "/fields/policy_number", "code": "required"}],
    }
    taken = perfect_detail(case_of("pol-001")).model_dump(mode="json")
    web.answers = [(422, problem), (200, {**taken, "state": "reviewed"})]
    site = _site(environment)

    refused = site.submit_review(_CLAIM, SubmitReviewRequest(fields={}))
    accepted = site.submit_review(_CLAIM, SubmitReviewRequest(fields={}))

    assert [(error.path, error.code) for error in refused.errors] == [
        ("/fields/policy_number", "required")
    ]
    assert accepted == Submission(status=200, state="reviewed")


@pytest.mark.parametrize("status", [429, 503, 504])
def test_an_answer_that_may_change_is_told_from_one_that_does_not(
    environment: str, web: _Web, status: int
) -> None:
    """Only the first is asked for again. The body stays out of the message."""
    web.answers = [(status, {}), (403, {"detail": "something personal"})]
    site = _site(environment)

    with pytest.raises(SiteBusyError, match=f"the API answered {status}"):
        site.claim(_CLAIM)
    with pytest.raises(SiteError) as refused:
        site.claim(_CLAIM)

    assert type(refused.value) is SiteError
    assert str(refused.value) == "the API answered 403"


def test_a_site_nobody_answers_at_is_busy(environment: str, web: _Web) -> None:
    """A dropped connection is no reason to throw a paid document away."""
    site = _site(environment)
    web.server.server_close()

    with pytest.raises(SiteBusyError, match="can't be reached"):
        site.claim(_CLAIM)


def test_an_answer_of_another_shape_is_an_error_without_its_values(
    environment: str, web: _Web
) -> None:
    """A Claim's values are personal, also in a message."""
    web.answers = [(200, {"claim_id": "Marisol Vance"})]

    with pytest.raises(SiteError, match="isn't a ClaimDetail") as error:
        _site(environment).claim(_CLAIM)

    assert "Marisol" not in str(error.value)


def test_the_redacted_copy_comes_from_the_intake_bucket(environment: str) -> None:
    """The one thing that no API shows."""
    boto3.session.Session().client("s3").put_object(
        Bucket="intake", Key=f"redacted/{_CLAIM}/{_UPLOAD}.txt", Body=b"[NAME]"
    )
    site = _site(environment)

    assert site.redacted_copy(_CLAIM, _UPLOAD) == "[NAME]"
    assert site.redacted_copy(_CLAIM, _CLAIM) is None


def test_the_sweeper_removes_only_the_evals_users_claims(environment: str) -> None:
    """Of any age, which the daily sweep doesn't."""
    sweeper = _Sweeper({"removed": 7})

    removed = _site(environment, sweeper).sweep()

    assert (removed, sweeper.calls) == (
        7,
        [
            {
                "FunctionName": "aip-c01-capstone-dev-claims-handling-sweeper",
                "Payload": '{"owner": "evals-adjuster"}',
            }
        ],
    )


def test_a_failed_sweep_is_an_error(environment: str) -> None:
    """Lambda answers 200 also then."""
    sweeper = _Sweeper({"errorMessage": "..."}, FunctionError="Unhandled")

    with pytest.raises(SiteError, match="the sweeper failed"):
        _site(environment, sweeper).sweep()


def test_an_environment_that_is_not_applied_is_named(moto: str) -> None:
    """With AWS's code only: its text may name the account."""
    assert moto

    with pytest.raises(SiteError) as error:
        _site("dev")

    assert str(error.value) == (
        "/aip-c01-capstone/dev/web/site-url can't be read: ParameterNotFound"
    )


def test_the_stack_calls_the_folder_of_the_copies_the_same() -> None:
    """Otherwise every Eval Run would find no copy to check."""
    stack = Path(__file__).parents[5] / "infra/stacks/claims-handling/locals.tf"

    assert re.findall(r'redacted += "([^"]+)"', stack.read_text()) == [REDACTED_PREFIX]
