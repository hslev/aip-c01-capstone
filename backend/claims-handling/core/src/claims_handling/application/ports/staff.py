"""The users of the system."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from claims_handling.domain import (
        AdjusterId,
    )


@dataclass(kw_only=True)
class StaffUsersUnavailableError(Unavailable):
    """The user directory can't answer now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class StaffUsersFailedError(UpstreamFailed):
    """The user directory refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class StaffUsers(Protocol):
    """The people and machines that can sign in."""

    async def find(self, username: str) -> AdjusterId | None:
        """The id that user's Claims are stored under, or None if there is no such user.

        Raises:
            StaffUsersUnavailableError: try again in seconds.
            StaffUsersFailedError: trying again won't help.
        """
        ...
