"""Reading one Claim."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.application.ports import ClaimNotFoundError

if TYPE_CHECKING:
    from claims_handling.application.ports import Claims
    from claims_handling.domain import AdjusterId, Claim, ClaimId


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimRequest:
    """Command: which Claim, and who asks."""

    caller: AdjusterId
    claim_id: ClaimId


@dataclass(frozen=True, slots=True, kw_only=True)
class GetClaim:
    """Read a Claim as its assigned Adjuster."""

    claims: Claims

    async def __call__(self, cmd: ClaimRequest) -> Claim:
        """Return the Claim if it is the caller's.

        Raises:
            ClaimNotFoundError: there is none, or it is another Adjuster's.
                The same error for both, so that ids can't be probed.
        """
        claim = await self.claims.get(cmd.claim_id)
        if claim.assignee != cmd.caller:
            raise ClaimNotFoundError(claim_id=cmd.claim_id)
        return claim
