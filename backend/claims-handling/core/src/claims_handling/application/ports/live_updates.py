"""Telling a browser that a Claim changed."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, NewType, Protocol, override

from claims_handling.domain import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.domain import (
        AdjusterId,
        ClaimId,
        ClaimState,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimStateChanged:
    """A Claim reached a state, and whose Claim it is.

    The assignee is in it so that whoever tells them needs no way to read Claims.
    """

    claim_id: ClaimId
    state: ClaimState
    assignee: AdjusterId


@dataclass(kw_only=True)
class ClaimEventsUnavailableError(Unavailable):
    """The event bus can't answer now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ClaimEventsFailedError(UpstreamFailed):
    """The event bus refused an event it should have taken."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} refused the event"


class ClaimEvents(Protocol):
    """Whoever wants to hear that a Claim has changed."""

    async def publish(self, event: ClaimStateChanged) -> None:
        """Tell them. It may arrive twice, late, or after a newer one.

        Raises:
            ClaimEventsUnavailableError: try again in seconds.
            ClaimEventsFailedError: trying again won't help.
        """
        ...


ConnectionId = NewType("ConnectionId", str)


@dataclass(kw_only=True)
class ConnectionsUnavailableError(Unavailable):
    """The list of connections can't be reached now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ConnectionsFailedError(UpstreamFailed):
    """The list of connections refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class Connections(Protocol):
    """Which open pages belong to which Adjuster.

    Each method may also raise ``ConnectionsUnavailableError`` (try again in seconds)
    or ``ConnectionsFailedError``.
    """

    async def add(
        self, connection: ConnectionId, *, adjuster: AdjusterId, expires_at: datetime
    ) -> None:
        """Remember it until about ``expires_at``. Safe to repeat."""
        ...

    async def remove(self, connection: ConnectionId) -> None:
        """Forget it, if it is there."""
        ...

    async def of(self, adjuster: AdjusterId) -> tuple[ConnectionId, ...]:
        """Every connection of theirs; some may be gone, a new one may be missing."""
        ...


@dataclass(kw_only=True)
class SocketsUnavailableError(Unavailable):
    """Messages can't be sent now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class SocketsFailedError(UpstreamFailed):
    """A message was refused that should have been sent."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} refused the message"


class Sockets(Protocol):
    """The open pages themselves."""

    async def send(self, connection: ConnectionId, event: ClaimStateChanged) -> bool:
        """Say that the Claim changed; False when nobody is there any more.

        Raises:
            SocketsUnavailableError: try again in seconds.
            SocketsFailedError: trying again won't help.
        """
        ...
