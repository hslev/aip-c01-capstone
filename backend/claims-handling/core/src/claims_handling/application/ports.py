"""What the use cases need from outside, with the errors each port raises."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import Conflict, NotFound, Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from datetime import datetime
    from uuid import UUID

    from claims_handling.domain import AdjusterId, Claim, ClaimId, NewClaim


class Clock(Protocol):
    """The current moment."""

    def now(self) -> datetime:
        """Now, in UTC."""
        ...


class IdGenerator(Protocol):
    """New identifiers."""

    def new_id(self) -> UUID:
        """A UUIDv7: ids sort by the time they were made."""
        ...


@dataclass(kw_only=True)
class ClaimNotFoundError(NotFound):
    """No such Claim, or it isn't the caller's: the two look the same on purpose."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"no Claim {self.claim_id}"


@dataclass(kw_only=True)
class ClaimAlreadyOpenedError(Conflict):
    """A Claim with this id is already stored."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"Claim {self.claim_id} is already open"


@dataclass(kw_only=True)
class ClaimsUnavailableError(Unavailable):
    """The Claims can't be reached now, for example while the database wakes up."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ClaimsStoreFailedError(UpstreamFailed):
    """The store refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class Claims(Protocol):
    """Every stored Claim.

    Each method may also raise ``ClaimsUnavailableError`` (try again in seconds;
    whether a write happened is unknown) or ``ClaimsStoreFailedError``.
    """

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store the Claim, its opener and what they entered, all or nothing.

        Takes the next Claim Number of the UTC year it was opened in. Numbers have
        no gaps: a failed open gives its number back.

        One Claim per opening key: when a Claim already has it, that Claim is
        returned as it is now and no number is taken, also when two opens race.
        So after ``ClaimsUnavailableError`` it is safe to open again.

        Raises:
            ClaimAlreadyOpenedError: another opening key opened a Claim with this id.
        """
        ...

    async def get(self, claim_id: ClaimId) -> Claim:
        """The Claim, whoever it is assigned to: the caller checks that.

        Raises:
            ClaimNotFoundError: there is none.
        """
        ...

    async def assigned_to(
        self, adjuster: AdjusterId, *, before: ClaimId | None, limit: int
    ) -> tuple[Claim, ...]:
        """Up to ``limit`` of an Adjuster's Claims, newest first, after ``before``."""
        ...
