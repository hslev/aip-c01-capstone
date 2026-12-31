"""Reading and changing the settlement sheet of a Claim."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.application.get_claim import ClaimRequest, GetClaim
from claims_handling.domain import (
    ClaimState,
    NotReviewedError,
    SheetContents,
    refuse_reviewed_facts,
)

if TYPE_CHECKING:
    from claims_handling.application.ports import Claims, Clock, SettlementSheets
    from claims_handling.domain import (
        AdjusterId,
        ClaimId,
        DamagedItem,
        SettlementFacts,
        SettlementSheet,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class GetSettlementSheet:
    """Read a Claim's sheet as its assigned Adjuster."""

    claims: Claims
    sheets: SettlementSheets

    async def __call__(self, cmd: ClaimRequest) -> SettlementSheet:
        """Return the sheet, an empty one if nobody has changed it yet.

        Raises:
            ClaimNotFoundError: there is no such Claim, or it is another Adjuster's.
        """
        claim = await GetClaim(claims=self.claims)(cmd)
        return await self.sheets.get(claim.id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetReplacement:
    """Command: everything the sheet should say from now on."""

    caller: AdjusterId
    claim_id: ClaimId
    # The revision of the sheet that the Adjuster changed.
    seen_revision: int
    items: tuple[DamagedItem, ...]
    facts: SettlementFacts


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaceSettlementSheet:
    """Save a Claim's sheet as its assigned Adjuster."""

    claims: Claims
    sheets: SettlementSheets
    clock: Clock

    async def __call__(self, cmd: SheetReplacement) -> SettlementSheet:
        """Return the sheet as it is stored now.

        Raises:
            ClaimNotFoundError: there is no such Claim, or it is another Adjuster's.
            NotReviewedError: the sheet can only change while the Claim is Reviewed.
            InvalidSettlementSheetError: too many items, or one id twice.
            InvalidSettlementFactsError: names every fact that the Review already has.
            StaleSheetError: the sheet changed since the Adjuster saw it.
        """
        claim = await GetClaim(claims=self.claims)(
            ClaimRequest(caller=cmd.caller, claim_id=cmd.claim_id)
        )
        if claim.state is not ClaimState.REVIEWED:
            raise NotReviewedError(claim_id=claim.id)
        contents = SheetContents(items=cmd.items, facts=cmd.facts)
        refuse_reviewed_facts(cmd.facts, await self.claims.reviewed_fields(claim.id))
        return await self.sheets.replace(
            claim.id,
            contents,
            seen_revision=cmd.seen_revision,
            at=self.clock.now(),
        )
