"""Events, connections and sockets in memory."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping
    from datetime import datetime

    from claims_handling.application import ClaimStateChanged, ConnectionId
    from claims_handling.domain import (
        AdjusterId,
    )


class InMemoryClaimEvents:
    """Implements ``ClaimEvents`` for nobody but the test."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        """Fail every event with ``failure``, if there is one."""
        self.failure = failure
        self.published: list[ClaimStateChanged] = []

    async def publish(self, event: ClaimStateChanged) -> None:
        """Remember it."""
        if self.failure is not None:
            raise self.failure
        self.published.append(event)


class InMemoryConnections:
    """Implements ``Connections``; ``expiries`` shows when each is forgotten."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        """Start without any; fail every call with ``failure``, if there is one."""
        self.failure = failure
        self.expiries: dict[ConnectionId, datetime] = {}
        self._adjusters: dict[ConnectionId, AdjusterId] = {}

    async def add(
        self, connection: ConnectionId, *, adjuster: AdjusterId, expires_at: datetime
    ) -> None:
        """Remember it."""
        self._check_available()
        self._adjusters[connection] = adjuster
        self.expiries[connection] = expires_at

    async def remove(self, connection: ConnectionId) -> None:
        """Forget it."""
        self._check_available()
        self._adjusters.pop(connection, None)
        self.expiries.pop(connection, None)

    async def of(self, adjuster: AdjusterId) -> tuple[ConnectionId, ...]:
        """In the order they were added."""
        self._check_available()
        return tuple(c for c, whose in self._adjusters.items() if whose == adjuster)

    def _check_available(self) -> None:
        if self.failure is not None:
            raise self.failure


class InMemorySockets:
    """Implements ``Sockets``: those in ``gone`` were closed, ``failures`` break."""

    def __init__(
        self,
        *,
        gone: Collection[ConnectionId] = (),
        failures: Mapping[ConnectionId, Exception] | None = None,
    ) -> None:
        """Everyone else gets their message."""
        self._gone = gone
        self._failures = failures or {}
        self.sent: list[tuple[ConnectionId, ClaimStateChanged]] = []

    async def send(self, connection: ConnectionId, event: ClaimStateChanged) -> bool:
        """Remember who was told what."""
        if connection in self._failures:
            raise self._failures[connection]
        if connection in self._gone:
            return False
        self.sent.append((connection, event))
        return True
