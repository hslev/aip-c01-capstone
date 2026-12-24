"""Telling an Adjuster's open pages that one of their Claims has changed.

A message only says "ask again": the page reads the Claim through the API. So a lost
message costs a moment, never a wrong value.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from claims_handling.application.ports import ClaimStateChanged
from claims_handling.domain import ClaimsHandlingError

if TYPE_CHECKING:
    from claims_handling.application.ports import (
        ClaimEvents,
        Claims,
        Clock,
        ConnectionId,
        Connections,
        SocketMetrics,
        Sockets,
    )
    from claims_handling.domain import AdjusterId, ClaimId

# API Gateway closes every connection after two hours.
_LONGEST_CONNECTION = timedelta(hours=2)
_log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class AnnounceState:
    """Publish the state a Claim is in, once it is stored."""

    claims: Claims
    events: ClaimEvents

    async def __call__(self, cmd: ClaimId) -> None:
        """Tell whoever listens, or log that it didn't work.

        Never fails its caller: the state is stored, and doing that again because
        nobody heard of it would be worse than a page that is late.
        """
        try:
            claim = await self.claims.get(cmd)
            await self.events.publish(
                ClaimStateChanged(
                    claim_id=claim.id, state=claim.state, assignee=claim.assignee
                )
            )
        except ClaimsHandlingError as error:
            _log.warning(
                "state change not announced",
                extra={"claim_id": str(cmd), "error_leaf": type(error).__name__},
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class NewConnection:
    """A page that was opened, and by whom."""

    id: ConnectionId
    adjuster: AdjusterId


@dataclass(frozen=True, slots=True, kw_only=True)
class Connect:
    """Remember an open page."""

    connections: Connections
    clock: Clock

    async def __call__(self, cmd: NewConnection) -> None:
        """Remember it for as long as it can last."""
        await self.connections.add(
            cmd.id,
            adjuster=cmd.adjuster,
            expires_at=self.clock.now() + _LONGEST_CONNECTION,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Disconnect:
    """Forget a page that was closed."""

    connections: Connections

    async def __call__(self, cmd: ConnectionId) -> None:
        """Forget it."""
        await self.connections.remove(cmd)


@dataclass(frozen=True, slots=True, kw_only=True)
class NotifyAdjuster:
    """Tell the assigned Adjuster's open pages, and nobody else's."""

    connections: Connections
    sockets: Sockets
    metrics: SocketMetrics

    async def __call__(self, cmd: ClaimStateChanged) -> None:
        """Tell each page once, and forget those that went away.

        Every page gets its turn before a failure is raised. Telling them all again
        is harmless.
        """
        failure: ClaimsHandlingError | None = None
        for connection in await self.connections.of(cmd.assignee):
            try:
                if not await self.sockets.send(connection, cmd):
                    await self.connections.remove(connection)
                    _log.info("stale connection removed")
            except ClaimsHandlingError as error:
                self.metrics.send_failed()
                failure = error
        if failure is not None:
            raise failure
