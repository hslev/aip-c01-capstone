"""The Persona token Lambda: ``persona_tokens.entrypoints.handler.handler``."""

import json
import logging
from base64 import b64decode
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict

from capstone_platform import HandlerRunner, configure_logging
from capstone_platform.tracing import annotate, configure_tracing, trace_id
from persona_tokens.application import Caller, IssuePersonaTokenCommand, UpstreamError
from persona_tokens.entrypoints.compose import compose
from persona_tokens.entrypoints.problems import problem_for
from persona_tokens.entrypoints.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from persona_tokens.application import IssuePersonaToken, PersonaToken


_log = logging.getLogger(__name__)
_SERVICE = "persona-tokens"

configure_logging(
    service=_SERVICE,
    first_party=["persona_tokens", "capstone_platform"],
    fields=["outcome", "persona_id", "sub"],
    trace_id=trace_id,
)
configure_tracing(distribution=_SERVICE)


class PersonaTokenRequest(BaseModel):
    """The body of a request."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    persona_id: str


class PersonaTokenHandler:
    """Answers ``POST /dev-tools/persona-token``."""

    def __init__(self, *, build: Callable[[], IssuePersonaToken]) -> None:
        """Keep ``build``: the first request pays for it, inside the catch-all."""
        self._build = build
        # One request at a time, and its two calls follow each other.
        self._runner = HandlerRunner(max_workers=1)
        self._issue: IssuePersonaToken | None = None

    def __call__(self, event: Mapping[str, Any], _context: object) -> dict[str, Any]:
        """Turn one API Gateway proxy event into its proxy response.

        Leaves one log line, whatever happens: who asked, for which Persona, and what
        came of it. It holds ids only, and none that the caller could make up.
        """
        line: dict[str, object] = {
            "request_id": event["requestContext"].get("requestId"),
        }
        try:
            token = self._runner.run(self._token_for(event, line))
        except Exception as error:  # noqa: BLE001 -- Lambda would print an uncaught error's message (expires 2027-12-31)
            problem = problem_for(error)
            status = HTTPStatus(problem["status"])
            if isinstance(error, UpstreamError):
                line["dependency"] = error.dependency
            _log.log(
                logging.ERROR if status.is_server_error else logging.INFO,
                "request handled",
                exc_info=error if status.is_server_error else None,
                extra={
                    **line,
                    "outcome": problem["type"],
                    "error_leaf": type(error).__name__,
                    "status": status.value,
                },
            )
            return _response(status, problem, content_type="application/problem+json")
        _log.info(
            "request handled",
            extra={**line, "outcome": "issued", "status": HTTPStatus.OK.value},
        )
        return _response(
            HTTPStatus.OK, _body_of(token), content_type="application/json"
        )

    def close(self) -> None:
        """Shut the event loop down (tests only)."""
        self._runner.close()

    async def _token_for(
        self, event: Mapping[str, Any], line: dict[str, object]
    ) -> PersonaToken:
        """Answer the request, adding what it finds out on the way to ``line``."""
        caller = _caller_of(event)
        line["sub"] = caller.sub
        if self._issue is None:
            self._issue = self._build()
        persona_id = _persona_id_in(event)
        # Any other text could be anything: a name, or a pasted password.
        if persona_id is not None and persona_id in self._issue.persona_ids:
            line["persona_id"] = persona_id
            annotate(persona_id=persona_id)
        return await self._issue(
            IssuePersonaTokenCommand(persona_id=persona_id, caller=caller)
        )


def _caller_of(event: Mapping[str, Any]) -> Caller:
    # The gateway has checked the token's signature, issuer and expiry.
    claims = event["requestContext"]["authorizer"]["claims"]
    # It hands a token's list over as comma-separated text.
    groups = str(claims.get("cognito:groups", "")).split(",")
    return Caller(
        sub=str(claims.get("sub", "")),
        groups=frozenset(group.strip() for group in groups),
        client_id=str(claims.get("aud", "")),
    )


def _persona_id_in(event: Mapping[str, Any]) -> str | None:
    """The id asked for, or None if the body is malformed.

    That isn't an error yet: the use case judges the caller first.
    """
    body = event.get("body") or ""
    try:
        request = PersonaTokenRequest.model_validate_json(
            b64decode(body) if event.get("isBase64Encoded") else body
        )
    except ValueError:  # pydantic's and base64's errors are both one
        return None
    return request.persona_id


def _body_of(token: PersonaToken) -> dict[str, object]:
    return {
        "id_token": token.id_token,
        "expires_at": token.expires_at.isoformat().replace("+00:00", "Z"),
    }


def _response(
    status: HTTPStatus, body: Mapping[str, object], *, content_type: str
) -> dict[str, Any]:
    return {
        "statusCode": status.value,
        # The answer belongs to one caller; no cache on the way may keep it.
        "headers": {"Content-Type": content_type, "Cache-Control": "no-store"},
        "body": json.dumps(body),
        "isBase64Encoded": False,
    }


handler = PersonaTokenHandler(build=lambda: compose(Settings()))
