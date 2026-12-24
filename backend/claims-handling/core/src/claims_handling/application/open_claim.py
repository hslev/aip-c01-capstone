"""Opening a Claim."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.domain import (
    Adjuster,
    ClaimId,
    LossDetails,
    NewClaim,
    PolicyNumber,
    Region,
)

if TYPE_CHECKING:
    from datetime import date

    from claims_handling.application.ports import Claims, Clock, IdGenerator
    from claims_handling.domain import AdjusterId, Claim


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenClaimByForm:
    """Command: an Adjuster opens a Claim from the details they typed."""

    caller: AdjusterId
    caller_name: str
    policy_number: str
    date_of_loss: date
    region: str


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenClaim:
    """Open a Claim, assigned to whoever opens it."""

    claims: Claims
    clock: Clock
    ids: IdGenerator

    async def __call__(self, cmd: OpenClaimByForm) -> Claim:
        """Return the Claim in Opened, with its Claim Number.

        Raises:
            MalformedPolicyNumberError: the policy number has the wrong format.
            UnknownRegionError: no Region has that code.
        """
        details = LossDetails(
            policy_number=PolicyNumber.parse(cmd.policy_number),
            date_of_loss=cmd.date_of_loss,
            region=Region.parse(cmd.region),
        )
        return await self.claims.open(
            NewClaim.by_form(
                claim_id=ClaimId(self.ids.new_id()),
                opener=Adjuster(id=cmd.caller, display_name=cmd.caller_name),
                opened_at=self.clock.now(),
                details=details,
                typed_policy_number=cmd.policy_number,
            )
        )
