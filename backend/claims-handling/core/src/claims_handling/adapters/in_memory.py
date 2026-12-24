"""The ``Claims`` port in memory, for tests of use cases and of entrypoints.

It lives here, not among the tests, because every deployable's tests need it. One
contract suite holds it to the same behaviour as the Postgres adapter.
"""

from typing import TYPE_CHECKING

from claims_handling.application import (
    ClaimAlreadyOpenedError,
    ClaimNotFoundError,
    ClaimsUnavailableError,
)
from claims_handling.domain import ClaimNumber

if TYPE_CHECKING:
    from claims_handling.domain import AdjusterId, Claim, ClaimId, NewClaim, OpeningKey


class InMemoryClaims:
    """Implements ``Claims``, with the two ways a database fails its caller.

    ``unavailable`` makes every call fail with it. ``lose_next_answer`` stores the
    next Claim but fails all the same, as when a commit's answer never arrives.
    """

    def __init__(self, *, unavailable: Exception | None = None) -> None:
        """Start without Claims."""
        self.unavailable = unavailable
        self.lose_next_answer = False
        self._claims: dict[ClaimId, Claim] = {}
        self._opened_by: dict[OpeningKey, ClaimId] = {}
        self._last_number: dict[int, int] = {}

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store the Claim under the next number of its year."""
        self._check_available()
        key = new_claim.opening.key
        if key in self._opened_by:
            return self._claims[self._opened_by[key]]
        if new_claim.id in self._claims:
            raise ClaimAlreadyOpenedError(claim_id=new_claim.id)
        year = new_claim.opening.opened_at.year
        sequence = self._last_number.get(year, 0) + 1
        claim = new_claim.numbered(ClaimNumber(year=year, sequence=sequence))
        self._last_number[year] = sequence
        self._claims[claim.id] = claim
        self._opened_by[key] = claim.id
        if self.lose_next_answer:
            self.lose_next_answer = False
            raise ClaimsUnavailableError(dependency="memory")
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
