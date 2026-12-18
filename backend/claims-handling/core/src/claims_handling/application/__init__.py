"""Claims Handling use cases.

Skeleton placeholder (#43): #12 replaces it with real use cases.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claims_handling.domain import Money


def needs_supervisor_approval(amount: Money, settlement_authority: Money) -> bool:
    """Tell whether a settlement exceeds the Adjuster's Settlement Authority."""
    return amount.cents > settlement_authority.cents


__all__ = ["needs_supervisor_approval"]
