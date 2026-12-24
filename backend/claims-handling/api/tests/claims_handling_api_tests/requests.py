"""API Gateway proxy events, as the REST API hands them to the Lambda."""

import json
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from claims_handling_api.handler import ApiHandler

DANA = "sub-dana"
SAM = "sub-sam"
DETAILS = {
    "opened_by": "form",
    "policy_number": "FL12345678",
    "date_of_loss": "2026-04-30",
    "region": "FL",
}
BY_UPLOAD = {"opened_by": "upload"}


@dataclass(frozen=True)
class LambdaContext:
    """The parts of a Lambda context that are read."""

    aws_request_id: str = "request-1"

    def get_remaining_time_in_millis(self) -> int:
        """What is left of the function's timeout."""
        return 20_000


@dataclass(frozen=True)
class Reply:
    """An HTTP response."""

    status: int
    headers: dict[str, str]
    text: str

    @property
    def json(self) -> dict[str, Any]:
        """The parsed body."""
        return json.loads(self.text)


def call(  # noqa: PLR0913 -- one keyword per part of a request (expires 2027-12-31)
    handler: ApiHandler,
    method: str,
    path: str,
    *,
    body: object = None,
    query: dict[str, str] | None = None,
    key: str | None = None,
    sub: str = DANA,
    groups: str | None = "adjuster",
) -> Reply:
    """Send one request as ``sub`` and return the response."""
    claims = {"sub": sub, "name": "Dana Reyes", "email": "dana@example.com"}
    if groups is not None:
        claims["cognito:groups"] = groups
    headers = {"content-type": "application/json"}
    if key is not None:
        headers["Idempotency-Key"] = key
    _, _, item = path.removeprefix("/").partition("/")
    _, _, action = item.partition("/")
    resource = "/claims/{claim_id}" if item else path
    result = handler(
        {
            "httpMethod": method,
            "path": path,
            "resource": f"{resource}/{action}" if action else resource,
            "headers": headers,
            "multiValueHeaders": {name: [value] for name, value in headers.items()},
            "queryStringParameters": query,
            "multiValueQueryStringParameters": (
                None if query is None else {k: [v] for k, v in query.items()}
            ),
            "body": body if body is None or isinstance(body, str) else json.dumps(body),
            "isBase64Encoded": False,
            "requestContext": {
                "stage": "api",
                "path": f"/api{path}",
                "requestId": "request-1",
                "authorizer": {"claims": claims},
            },
        },
        LambdaContext(),  # ty: ignore[invalid-argument-type] -- only what the API reads (expires 2027-12-31)
    )
    headers = {k: v[0] for k, v in (result.get("multiValueHeaders") or {}).items()}
    headers |= result.get("headers") or {}
    return Reply(status=result["statusCode"], headers=headers, text=result["body"])


def new_key() -> str:
    """A key as the web client makes one per dialog."""
    return str(uuid.uuid4())
