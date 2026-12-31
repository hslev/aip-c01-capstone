"""An Adjuster reads and changes the settlement sheet of their Claim."""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from claims_handling.adapters import InMemoryClaims, InMemorySettlementSheets
from claims_handling.application import (
    ClaimNotFoundError,
    ClaimRequest,
    GetSettlementSheet,
    ReplaceSettlementSheet,
    SheetReplacement,
)
from claims_handling.domain import (
    BLANK_FACTS,
    BuildingType,
    InvalidSettlementFactsError,
    InvalidSettlementSheetError,
    NotReviewedError,
    Occupancy,
    StaleSheetError,
)

from .builders import (
    ADJUSTER,
    NOON,
    OTHER_ADJUSTER,
    FixedClock,
    damaged_item,
    new_claim,
    reviewed_claim,
)

if TYPE_CHECKING:
    from claims_handling.domain import AdjusterId, ClaimId, SettlementSheet


class _System:
    """One Adjuster's Claim and its sheet, in memory."""

    def __init__(self) -> None:
        self.claims = InMemoryClaims()
        self.sheets = InMemorySettlementSheets(self.claims)

    async def reviewed_claim(self, **corrections: str) -> ClaimId:
        return (await reviewed_claim(self.claims, **corrections)).id

    async def read(
        self, claim_id: ClaimId, *, caller: AdjusterId = ADJUSTER
    ) -> SettlementSheet:
        return await GetSettlementSheet(claims=self.claims, sheets=self.sheets)(
            ClaimRequest(caller=caller, claim_id=claim_id)
        )

    async def save(self, change: SheetReplacement) -> SettlementSheet:
        return await ReplaceSettlementSheet(
            claims=self.claims, sheets=self.sheets, clock=FixedClock(NOON)
        )(change)


@pytest.fixture
def system() -> _System:
    """Nothing in it yet."""
    return _System()


def _one_item(claim_id: ClaimId, *, seen_revision: int = 0) -> SheetReplacement:
    return SheetReplacement(
        caller=ADJUSTER,
        claim_id=claim_id,
        seen_revision=seen_revision,
        items=(damaged_item(),),
        facts=BLANK_FACTS,
    )


async def test_a_change_is_there_the_next_time(system: _System) -> None:
    """The Adjuster can stop anywhere and go on later."""
    claim_id = await system.reviewed_claim()
    empty = await system.read(claim_id)
    change = _one_item(claim_id, seen_revision=empty.revision)

    saved = await system.save(change)

    assert (saved.revision, saved.changed_at) == (1, NOON)
    assert saved.contents.items == change.items
    assert await system.read(claim_id) == saved


async def test_another_adjusters_sheet_doesnt_exist(system: _System) -> None:
    """The same answer as for a Claim that isn't there."""
    claim_id = await system.reviewed_claim()

    with pytest.raises(ClaimNotFoundError):
        await system.read(claim_id, caller=OTHER_ADJUSTER)
    with pytest.raises(ClaimNotFoundError):
        await system.save(replace(_one_item(claim_id), caller=OTHER_ADJUSTER))


async def test_a_claim_that_isnt_reviewed_has_no_sheet_to_change(
    system: _System,
) -> None:
    """Whatever else is wrong with the request: nothing in it could be right."""
    claim = await system.claims.open(new_claim())
    twice = (damaged_item(),) * 2

    with pytest.raises(NotReviewedError):
        await system.save(replace(_one_item(claim.id), items=twice))


async def test_a_change_based_on_an_old_sheet_is_refused(system: _System) -> None:
    """Two tabs, one Claim."""
    claim_id = await system.reviewed_claim()
    saved = await system.save(_one_item(claim_id))

    with pytest.raises(StaleSheetError):
        await system.save(_one_item(claim_id))

    assert await system.read(claim_id) == saved


async def test_the_sheet_adds_to_the_review_and_never_contradicts_it(
    system: _System,
) -> None:
    """The reviewed value is the one that counts, and it stays as submitted."""
    claim_id = await system.reviewed_claim(building_type="single_family")
    before = await system.claims.reviewed_fields(claim_id)
    facts = replace(BLANK_FACTS, building_type=BuildingType.CONDOMINIUM)

    with pytest.raises(InvalidSettlementFactsError):
        await system.save(replace(_one_item(claim_id), facts=facts))
    await system.save(
        replace(
            _one_item(claim_id),
            facts=replace(BLANK_FACTS, occupancy=Occupancy.SEASONAL_RESIDENCE),
        )
    )

    assert await system.claims.reviewed_fields(claim_id) == before


async def test_one_item_cant_be_listed_twice(system: _System) -> None:
    """A recommendation answers per item, so it couldn't tell the two apart."""
    claim_id = await system.reviewed_claim()

    with pytest.raises(InvalidSettlementSheetError):
        await system.save(replace(_one_item(claim_id), items=(damaged_item(),) * 2))
