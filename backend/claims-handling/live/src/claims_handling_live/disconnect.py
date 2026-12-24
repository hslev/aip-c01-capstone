"""``$disconnect``: forgets a page (``claims_handling_live.disconnect.handler``)."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from claims_handling.application import ConnectionId
from claims_handling_live.route import RouteHandler

if TYPE_CHECKING:
    from claims_handling_live.compose import UseCases
    from claims_handling_live.route import Event


async def disconnect(use_cases: UseCases, event: Event) -> dict[str, Any]:
    """Forget it. API Gateway only tries to call this, so items also expire."""
    await use_cases.disconnect(ConnectionId(event["requestContext"]["connectionId"]))
    return {"statusCode": int(HTTPStatus.OK)}


handler = RouteHandler("disconnect", disconnect)
