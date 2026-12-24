"""Decides who may open the WebSocket: ``claims_handling_live.authorizer.handler``.

API Gateway calls it once per connection, for ``$connect``. A browser can't set an
``Authorization`` header on a WebSocket, so the ID token comes as the second
subprotocol. It is a header, unlike a query, which logs and histories keep.
"""

import logging
from typing import TYPE_CHECKING, Any

from claims_handling_live.compose import compose_tokens
from claims_handling_live.settings import Settings
from claims_handling_live.tokens import TokenRefusedError
from contracts.claims_handling.live import SUBPROTOCOL

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from claims_handling_live.tokens import IdTokens

_log = logging.getLogger(__name__)
_PROTOCOLS = "sec-websocket-protocol"


class Authorizer:
    """The Lambda authorizer. Whatever goes wrong, the answer is no."""

    def __init__(self, *, build: Callable[[], IdTokens]) -> None:
        """Keep ``build``: the first request pays for it, inside the catch-all."""
        self._build = build
        self._tokens: IdTokens | None = None

    def __call__(self, event: Mapping[str, Any], _context: object) -> dict[str, Any]:
        """Allow the connection for the token's owner, or refuse it."""
        try:
            token = _token_in(event)
            if self._tokens is None:
                self._tokens = self._build()
            adjuster = self._tokens.adjuster_in(token)
        except TokenRefusedError as error:
            _log.info("connection refused", extra={"error_leaf": type(error).__name__})
            return _policy(event, "Deny", principal="nobody")
        except Exception as error:  # noqa: BLE001 -- Lambda would print an uncaught error's message (expires 2027-12-31)
            _log.exception(
                "authorizer failed", extra={"error_leaf": type(error).__name__}
            )
            return _policy(event, "Deny", principal="nobody")
        # `$connect` and the access log read it as `authorizer.sub`.
        return {
            **_policy(event, "Allow", principal=adjuster),
            "context": {"sub": adjuster},
        }


def _token_in(event: Mapping[str, Any]) -> str:
    # HTTP header names have no case, and API Gateway passes on what the client wrote.
    offered: list[str] = [
        protocol.strip()
        for name, value in (event.get("headers") or {}).items()
        if name.lower() == _PROTOCOLS
        for protocol in str(value).split(",")
    ]
    match offered:
        case [known, token] if known == SUBPROTOCOL:
            return token
        case _:
            msg = "no token"
            raise TokenRefusedError(msg)


def _policy(event: Mapping[str, Any], effect: str, *, principal: str) -> dict[str, Any]:
    return {
        "principalId": principal,
        "policyDocument": {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Action": "execute-api:Invoke",
                    "Effect": effect,
                    "Resource": event["methodArn"],
                }
            ],
        },
    }


handler = Authorizer(build=lambda: compose_tokens(Settings()))
