"""Claims Handling use cases.

Skeleton placeholder (#43): #12 replaces it with real use cases.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claims_handling.domain import Money


@dataclass(frozen=True, slots=True, kw_only=True)
class SettlementAuthorityCheck:
    """Command: a proposed settlement and the Adjuster's Settlement Authority."""

    amount: Money
    settlement_authority: Money


@dataclass(frozen=True, slots=True, kw_only=True)
class SettlementAuthorityResult:
    """Whether a supervisor must approve the settlement."""

    needs_supervisor_approval: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckSettlementAuthority:
    """Tell whether a settlement exceeds the Adjuster's Settlement Authority."""

    async def __call__(
        self, cmd: SettlementAuthorityCheck
    ) -> SettlementAuthorityResult:
        """Decide on the command's amounts."""
        return SettlementAuthorityResult(
            needs_supervisor_approval=cmd.amount > cmd.settlement_authority
        )


__all__ = [
    "CheckSettlementAuthority",
    "SettlementAuthorityCheck",
    "SettlementAuthorityResult",
]
