"""The API Lambda: ``claims_handling_api.handler.handler``."""

import logging
import time
from base64 import b64decode
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from capstone_platform import configure_logging
from capstone_platform.tracing import configure_tracing, trace_id
from claims_handling.adapters import LOG_FIELDS
from claims_handling.application import ADJUSTER_ROLE
from claims_handling_api.compose import compose
from claims_handling_api.problems import problem, problem_for
from claims_handling_api.settings import Settings
from claims_handling_api.telemetry import SERVICE

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from aws_lambda_powertools.event_handler import APIGatewayRestResolver, Response
    from aws_lambda_powertools.utilities.typing import LambdaContext

_log = logging.getLogger(__name__)

# A REST API can't limit a body itself without WAF, which costs $5 a month.
LARGEST_BODY = 64 * 1024
_NO_STORE = {"Cache-Control": "no-store"}

configure_logging(
    service=SERVICE,
    first_party=[
        "claims_handling",
        "claims_handling_api",
        "capstone_platform",
    ],
    fields=LOG_FIELDS,
    trace_id=trace_id,
)
configure_tracing(distribution=SERVICE)


class ApiHandler:
    """Answers every request, including the ones that never reach a route."""

    def __init__(self, *, build: Callable[[], APIGatewayRestResolver]) -> None:
        """Keep ``build``: the first request pays for it, inside the catch-all."""
        self._build = build
        self._app: APIGatewayRestResolver | None = None

    def __call__(
        self, event: Mapping[str, Any], context: LambdaContext
    ) -> dict[str, Any]:
        """Turn one API Gateway proxy event into its proxy response."""
        started = time.monotonic()
        response = self._answer(event, context)
        # Every answer belongs to one caller; no cache on the way may keep it.
        response["headers"] = {**(response.get("headers") or {}), **_NO_STORE}
        _log.info(
            "request handled",
            extra={
                # The route's template: a real path or query can hold an id.
                "route": f"{event['httpMethod']} {event['resource']}",
                "status": response["statusCode"],
                "duration_ms": round((time.monotonic() - started) * 1000),
                "request_id": event["requestContext"].get("requestId"),
                "sub": _token_claims(event).get("sub"),
            },
        )
        return response

    def _answer(
        self, event: Mapping[str, Any], context: LambdaContext
    ) -> dict[str, Any]:
        try:
            refusal = _refusal(event)
            if refusal is not None:
                return _to_proxy_response(refusal)
            if self._app is None:
                self._app = self._build()
            return self._app.resolve(event, context)
        except Exception as error:  # noqa: BLE001 -- Lambda would print an uncaught error's message (expires 2027-12-31)
            return _to_proxy_response(problem_for(error))


def _refusal(event: Mapping[str, Any]) -> Response[str] | None:
    # Before the resolver, which would parse the body first.
    if ADJUSTER_ROLE not in _groups(event):
        return problem("Forbidden", detail="Only Adjusters can work with Claims.")
    if _body_size(event) > LARGEST_BODY:
        return problem(
            "InvalidInput",
            status=HTTPStatus.CONTENT_TOO_LARGE,
            detail="A request body may hold 64 KB at most.",
        )
    return None


def _token_claims(event: Mapping[str, Any]) -> Mapping[str, Any]:
    authorizer = event["requestContext"].get("authorizer") or {}
    return authorizer.get("claims") or {}


def _groups(event: Mapping[str, Any]) -> set[str]:
    # API Gateway hands a token's list over as comma-separated text.
    groups = str(_token_claims(event).get("cognito:groups", ""))
    return {group.strip() for group in groups.split(",")}


def _body_size(event: Mapping[str, Any]) -> int:
    body = event.get("body") or ""
    return len(b64decode(body) if event.get("isBase64Encoded") else body.encode())


def _to_proxy_response(response: Response[str]) -> dict[str, Any]:
    return {
        "statusCode": int(response.status_code),
        "headers": {"Content-Type": response.content_type},
        "body": response.body,
        "isBase64Encoded": False,
    }


handler = ApiHandler(build=lambda: compose(Settings()))
