"""What ``$connect`` and ``$disconnect`` share: wiring, and an answer in any case."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from capstone_platform import HandlerRunner, LambdaShell
from claims_handling.application import Unavailable, UpstreamFailed
from claims_handling_live.compose import UseCases, compose
from claims_handling_live.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Mapping

type Event = Mapping[str, Any]
type Build = Callable[[], tuple[UseCases, HandlerRunner]]
type Route = Callable[[UseCases, Event], Coroutine[Any, Any, dict[str, Any]]]

_REFUSAL: dict[str, Any] = {"statusCode": int(HTTPStatus.INTERNAL_SERVER_ERROR)}


def build() -> tuple[UseCases, HandlerRunner]:
    """The function's own wiring, on the settings the stack gives it."""
    settings = Settings()
    return compose(settings), HandlerRunner(max_workers=settings.concurrency)


class RouteHandler:
    """The Lambda handler of one route of the WebSocket API."""

    def __init__(self, operation: str, route: Route, *, build: Build = build) -> None:
        """Keep ``build``: the first event pays for it, inside the catch-all."""
        self._operation = operation
        self._route = route
        self._shell = LambdaShell(
            build=build,
            failed="route failed",
            categories=(Unavailable, UpstreamFailed),
            otherwise=UpstreamFailed.__name__,
        )

    def __call__(self, event: Event, _context: object) -> dict[str, Any]:
        """Answer API Gateway; any status but 200 refuses a connection."""
        return self._shell.run(
            lambda use_cases: self._route(use_cases, event),
            fields={"operation": self._operation},
            instead=dict(_REFUSAL),
        )
