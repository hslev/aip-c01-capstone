"""Likely Duplicate: another Claim that may be about the same loss."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime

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
