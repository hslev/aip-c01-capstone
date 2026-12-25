"""Opening a Claim."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.domain import (
    Adjuster,
    ClaimId,
    LossDetails,
    NewClaim,
    Opening,
    OpeningKey,
    PolicyNumber,
    Region,
    UploadId,
)

if TYPE_CHECKING:
    from datetime import date

    from claims_handling.application.ports import Claims, Clock, IdGenerator
    from claims_handling.domain import AdjusterId, Claim


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenClaimByForm:
    """Command: an Adjuster opens a Claim from the details they typed.

    ``idempotency_key`` names the request: sent again, it opens no second Claim.
    """

    caller: AdjusterId
    caller_name: str
    idempotency_key: str
    policy_number: str
    date_of_loss: date
    region: str


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenClaimByUpload:
    """Command: an Adjuster opens a Claim for a Proof of Loss they will upload."""

    caller: AdjusterId
    caller_name: str
    idempotency_key: str


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenClaim:
    """Open a Claim, assigned to whoever opens it."""

    claims: Claims
    clock: Clock
    ids: IdGenerator

    async def __call__(self, cmd: OpenClaimByForm | OpenClaimByUpload) -> Claim:
        """Return the Claim in Opened, with its Claim Number.

        A repeated command returns the Claim it opened before, as it is now.

        Raises:
            MalformedPolicyNumberError: the policy number has the wrong format.
            UnknownRegionError: no Region has that code.
        """
        claim_id = ClaimId(self.ids.new_id())
        opening = Opening(
            opener=Adjuster(id=cmd.caller, display_name=cmd.caller_name),
            opened_at=self.clock.now(),
            key=OpeningKey.derive(
                opener=cmd.caller, idempotency_key=cmd.idempotency_key
            ),
        )
        match cmd:
            case OpenClaimByForm():
                new_claim = NewClaim.by_form(
                    claim_id=claim_id,
                    opening=opening,
                    details=LossDetails(
                        policy_number=PolicyNumber.parse(cmd.policy_number),
                        date_of_loss=cmd.date_of_loss,
                        region=Region.parse(cmd.region),
                    ),
                    typed_policy_number=cmd.policy_number,
                )
            case OpenClaimByUpload():
                new_claim = NewClaim.by_upload(
                    claim_id=claim_id,
                    opening=opening,
                    upload_id=UploadId(self.ids.new_id()),
                )
        return await self.claims.open(new_claim)
