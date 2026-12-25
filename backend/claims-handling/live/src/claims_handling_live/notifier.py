"""Tells an Adjuster's open pages of a change: ``notifier.handler``.

EventBridge calls it for each ``ClaimStateChanged``. A failure makes Lambda try again,
twice, and then put the event into the queue of undelivered ones.
"""

import logging
from typing import TYPE_CHECKING

from capstone_platform import LambdaShell
from capstone_platform.tracing import annotate
from claims_handling.adapters.claim_events import state_change_in
from claims_handling.application import Unavailable, UpstreamFailed
from claims_handling_live.route import build

if TYPE_CHECKING:
    from claims_handling_live.compose import UseCases
    from claims_handling_live.route import Build, Event

_log = logging.getLogger(__name__)


class Notifier:
    """The Lambda handler of the bus's rule."""

    def __init__(self, *, build: Build = build) -> None:
        """Keep ``build``: the first event pays for it, inside the catch-all."""
        self._shell = LambdaShell(
            build=build,
            failed="notifier failed",
            categories=(Unavailable, UpstreamFailed),
            otherwise=UpstreamFailed.__name__,
        )

    def __call__(self, event: Event, _context: object) -> None:
        """Tell them once.

        Raises:
            Exception: named after its category of ADR 0003, with the leaf's name as
                its message, because Lambda prints it.
        """
        ids: dict[str, str] = {}

        async def notify(use_cases: UseCases) -> None:
            change = state_change_in(event)
            ids["claim_id"] = str(change.claim_id)
            annotate(**ids)
            await use_cases.notify_adjuster(change)

        self._shell.run(notify, fields=ids)
        _log.info("adjuster notified", extra=ids)


handler = Notifier()
