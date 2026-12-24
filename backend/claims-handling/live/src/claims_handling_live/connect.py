"""``$connect``: remembers an open page (``claims_handling_live.connect.handler``)."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from claims_handling.application import AdjusterId, ConnectionId, NewConnection
from claims_handling_live.route import RouteHandler
from contracts.claims_handling.live import SUBPROTOCOL

if TYPE_CHECKING:
    from claims_handling_live.compose import UseCases
    from claims_handling_live.route import Event


async def connect(use_cases: UseCases, event: Event) -> dict[str, Any]:
    """Remember whose connection it is, as the authorizer said."""
    context = event["requestContext"]
    await use_cases.connect(
        NewConnection(
            id=ConnectionId(context["connectionId"]),
            adjuster=AdjusterId(context["authorizer"]["sub"]),
        )
    )
    # A browser closes a connection whose answer names none of its subprotocols. Only
    # this one: the other is the token.
    return {
        "statusCode": int(HTTPStatus.OK),
        "headers": {"Sec-WebSocket-Protocol": SUBPROTOCOL},
    }


handler = RouteHandler("connect", connect)
