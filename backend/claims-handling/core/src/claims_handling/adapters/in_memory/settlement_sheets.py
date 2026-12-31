"""The store of settlement sheets in memory."""

from typing import TYPE_CHECKING

from claims_handling.application import ClaimNotFoundError
from claims_handling.domain import ClaimState, NotReviewedError, SettlementSheet

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.adapters.in_memory.claims import InMemoryClaims
    from claims_handling.domain import ClaimId, SheetContents


class InMemorySettlementSheets:
    """Implements ``SettlementSheets`` for the Claims of an ``InMemoryClaims``.

    It asks them what state a Claim is in, and fails when they do.
    """

    def __init__(self, claims: InMemoryClaims) -> None:
        """Start without sheets."""
        self._claims = claims
        self._sheets: dict[ClaimId, SettlementSheet] = {}

    async def get(self, claim_id: ClaimId) -> SettlementSheet:
        """The stored sheet, unless its Claim is gone."""
        if await self._state_of(claim_id) is None:
            return SettlementSheet.unsaved()
        return self._sheets.get(claim_id, SettlementSheet.unsaved())

    async def replace(
        self,
        claim_id: ClaimId,
        contents: SheetContents,
        *,
        seen_revision: int,
        at: datetime,
    ) -> SettlementSheet:
        """Nothing else runs between the check and the change."""
        if await self._state_of(claim_id) is not ClaimState.REVIEWED:
            raise NotReviewedError(claim_id=claim_id)
        sheet = self._sheets.get(claim_id, SettlementSheet.unsaved()).replaced(
            claim_id, contents, seen_revision=seen_revision, at=at
        )
        self._sheets[claim_id] = sheet
        return sheet

    async def _state_of(self, claim_id: ClaimId) -> ClaimState | None:
        try:
            return (await self._claims.get(claim_id)).state
        except ClaimNotFoundError:
            return None
