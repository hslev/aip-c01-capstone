"""The store of settlement sheets."""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.domain import ClaimId, SettlementSheet, SheetContents


class SettlementSheets(Protocol):
    """One sheet per Claim, which goes when its Claim goes.

    Each method may also raise ``ClaimsUnavailableError`` (try again in seconds;
    whether a write happened is unknown) or ``ClaimsStoreFailedError``: the sheets are
    in the same database as the Claims.
    """

    async def get(self, claim_id: ClaimId) -> SettlementSheet:
        """The sheet as it is now; an unsaved one when nobody has changed it yet."""
        ...

    async def replace(
        self,
        claim_id: ClaimId,
        contents: SheetContents,
        *,
        seen_revision: int,
        at: datetime,
    ) -> SettlementSheet:
        """Store ``contents`` as the next revision, and return the sheet.

        Contents that are stored already change nothing, so after
        ``ClaimsUnavailableError`` it is safe to replace again.

        Raises:
            NotReviewedError: the Claim isn't Reviewed, or isn't there.
            StaleSheetError: somebody changed the sheet after ``seen_revision``. Of two
                changes at once, one gets this.
        """
        ...
