"""What ``$connect`` and ``$disconnect`` share: wiring, logging and the catch-all."""

import logging
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from capstone_platform import HandlerRunner
from claims_handling_live.compose import UseCases, compose
from claims_handling_live.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Mapping

type Event = Mapping[str, Any]
type Build = Callable[[], tuple[UseCases, HandlerRunner]]
type Route = Callable[[UseCases, Event], Coroutine[Any, Any, dict[str, Any]]]

_log = logging.getLogger(__name__)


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
        self._build = build
        self._built: tuple[UseCases, HandlerRunner] | None = None

    def __call__(self, event: Event, _context: object) -> dict[str, Any]:
        """Answer API Gateway; any status but 200 refuses a connection."""
        try:
            if self._built is None:
                self._built = self._build()
            use_cases, runner = self._built
            return runner.run(self._route(use_cases, event))
        except Exception as error:  # noqa: BLE001 -- Lambda would print an uncaught error's message (expires 2027-12-31)
            _log.exception(
                "route failed",
                extra={
                    "operation": self._operation,
                    "error_leaf": type(error).__name__,
                },
            )
            return {"statusCode": int(HTTPStatus.INTERNAL_SERVER_ERROR)}
