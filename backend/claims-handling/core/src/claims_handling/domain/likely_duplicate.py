"""Likely Duplicate: another Claim that may be about the same loss."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from claims_handling.domain.errors import FieldProblem, InvalidInput

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.domain.claim import ClaimId
    from claims_handling.domain.claim_number import ClaimNumber


@dataclass(frozen=True, slots=True, kw_only=True)
class LikelyDuplicate:
    """What an Adjuster may know of the other Claim, whoever it is assigned to.

    Enough to ask a colleague about it. Without an id, because the Claim itself
    stays out of reach.
    """

    number: ClaimNumber
    # The display name of whoever opened it.
    opened_by: str
    # When a Review said it was checked.
    acknowledged_at: datetime | None


@dataclass(kw_only=True)
class UnacknowledgedDuplicateError(InvalidInput):
    """A Review that doesn't say its Likely Duplicate was checked."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"the Likely Duplicate of Claim {self.claim_id} isn't checked yet"

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        return (FieldProblem(field="duplicate_acknowledged", code="required"),)
