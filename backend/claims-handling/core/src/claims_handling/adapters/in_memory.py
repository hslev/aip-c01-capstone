"""The ``Claims`` port in memory, for tests of use cases and of entrypoints.

It lives here, not among the tests, because every deployable's tests need it. One
contract suite holds it to the same behaviour as the Postgres adapter.
"""

from typing import TYPE_CHECKING

from claims_handling.application import ClaimAlreadyOpenedError, ClaimNotFoundError
from claims_handling.domain import ClaimNumber

if TYPE_CHECKING:
    from claims_handling.domain import AdjusterId, Claim, ClaimId, NewClaim


class InMemoryClaims:
    """Implements ``Claims``; ``unavailable`` makes every call fail with it."""

    def __init__(self, *, unavailable: Exception | None = None) -> None:
        """Start without Claims."""
        self.unavailable = unavailable
        self._claims: dict[ClaimId, Claim] = {}
        self._last_number: dict[int, int] = {}

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store the Claim under the next number of its year."""
        self._check_available()
        if new_claim.id in self._claims:
            raise ClaimAlreadyOpenedError(claim_id=new_claim.id)
        year = new_claim.opened_at.year
        sequence = self._last_number.get(year, 0) + 1
        claim = new_claim.numbered(ClaimNumber(year=year, sequence=sequence))
        self._last_number[year] = sequence
        self._claims[claim.id] = claim
        return claim

    async def get(self, claim_id: ClaimId) -> Claim:
        """The Claim, whoever it is assigned to."""
        self._check_available()
        try:
            return self._claims[claim_id]
        except KeyError:
            raise ClaimNotFoundError(claim_id=claim_id) from None

    async def assigned_to(
        self, adjuster: AdjusterId, *, before: ClaimId | None, limit: int
    ) -> tuple[Claim, ...]:
        """An Adjuster's Claims by descending id."""
        self._check_available()
        theirs = [
            claim
            for claim in self._claims.values()
            if claim.assignee == adjuster and (before is None or claim.id < before)
        ]
        return tuple(sorted(theirs, key=lambda c: c.id, reverse=True)[:limit])

    def _check_available(self) -> None:
        if self.unavailable is not None:
            raise self.unavailable
