"""Tells an Adjuster's open pages of a change: ``notifier.handler``.

EventBridge calls it for each ``ClaimStateChanged``. A failure makes Lambda try again,
twice, and then put the event into the queue of undelivered ones.
"""

import logging
from typing import TYPE_CHECKING

from capstone_platform import task_error
from capstone_platform.tracing import annotate
from claims_handling.adapters.claim_events import state_change_in
from claims_handling.application import Unavailable, UpstreamFailed
from claims_handling_live.route import build

if TYPE_CHECKING:
    from capstone_platform import HandlerRunner
    from claims_handling_live.compose import UseCases
    from claims_handling_live.route import Build, Event

_log = logging.getLogger(__name__)


class Notifier:
    """The Lambda handler of the bus's rule."""

    def __init__(self, *, build: Build = build) -> None:
        """Keep ``build``: the first event pays for it, inside the catch-all."""
        self._build = build
        self._built: tuple[UseCases, HandlerRunner] | None = None

    def __call__(self, event: Event, _context: object) -> None:
        """Tell them once.

        Raises:
            Exception: named after its category of ADR 0003, with the leaf's name as
                its message, because Lambda prints it.
        """
        ids: dict[str, str] = {}
        try:
            change = state_change_in(event)
            ids["claim_id"] = str(change.claim_id)
            annotate(**ids)
            if self._built is None:
                self._built = self._build()
            use_cases, runner = self._built
            runner.run(use_cases.notify_adjuster(change))
        except Exception as error:  # noqa: BLE001 -- the entrypoint's one catch-all (expires 2027-12-31)
            failure = task_error(
                error,
                categories=(Unavailable, UpstreamFailed),
                otherwise=UpstreamFailed.__name__,
            )
            _log.exception(
                "notifier failed",
                extra={
                    **ids,
                    "error_category": type(failure).__name__,
                    "error_leaf": type(error).__name__,
                },
            )
            raise failure from None
        _log.info("adjuster notified", extra=ids)


handler = Notifier()
