"""The ``SettlementSheets`` port behaves the same in memory and on Postgres."""

import asyncio
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, override

import pytest

from capstone_platform.named_queries import load_queries
from claims_handling.adapters import InMemoryClaims, InMemorySettlementSheets
from claims_handling.adapters.postgres import (
    QUERIES,
    PostgresClaims,
    PostgresSettlementSheets,
)
from claims_handling.domain import (
    BLANK_FACTS,
    BelowFloorLimits,
    BuildingType,
    ClaimId,
    ItemLocation,
    NotReviewedError,
    Occupancy,
    SettlementFacts,
    SettlementSheet,
    SheetContents,
    StaleSheetError,
)

from .builders import ADJUSTER, NOON, damaged_item, new_claim, reviewed_claim

if TYPE_CHECKING:
    from capstone_platform.data_api import DataApi
    from claims_handling.application import Claims, SettlementSheets

LATER = NOON + timedelta(minutes=5)

FULL = SheetContents(
    items=(
        damaged_item(description="Carpet, 12' x 14' \"wool\"\nglued: ünïcode"),
        replace(
            damaged_item(location=ItemLocation.OUTSIDE),
            age_years=None,
            condition_note=None,
        ),
        damaged_item(location=ItemLocation.BELOW_ELEVATED_FLOOR),
    ),
    facts=SettlementFacts(
        full_replacement_cost_cents=1_000_000_000,
        below_floor_limits=BelowFloorLimits.APPLY,
        coverage_a_limit_cents=25_000_000,
        coverage_a_deductible_cents=0,
        coverage_b_limit_cents=10_000_001,
        coverage_b_deductible_cents=125_000,
        building_type=BuildingType.CONDOMINIUM,
        occupancy=Occupancy.SEASONAL_RESIDENCE,
    ),
)
SMALL = SheetContents(items=(damaged_item(),), facts=BLANK_FACTS)
UNSAVED = SettlementSheet(
    revision=0, contents=SheetContents(items=(), facts=BLANK_FACTS), changed_at=None
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Store:
    """The sheets under test, next to the Claims they belong to."""

    claims: Claims
    sheets: SettlementSheets

    async def reviewed_claim(self) -> ClaimId:
        """A Claim whose sheet can change."""
        return (await reviewed_claim(self.claims)).id


class SettlementSheetsContract(ABC):
    """What every implementation of ``SettlementSheets`` does."""

    @abstractmethod
    @pytest.fixture
    def store(self) -> Store:
        """The implementation under test, holding nothing."""

    async def test_a_sheet_nobody_saved_is_empty(self, store: Store) -> None:
        """The page shows an empty sheet, not an error."""
        claim_id = await store.reviewed_claim()

        assert await store.sheets.get(claim_id) == UNSAVED

    async def test_a_saved_sheet_reads_back_the_same(self, store: Store) -> None:
        """Every value and the order of the items, and no other Claim's sheet."""
        claim_id, other_id = await store.reviewed_claim(), await store.reviewed_claim()

        saved = await store.sheets.replace(claim_id, FULL, seen_revision=0, at=NOON)

        assert saved == SettlementSheet(revision=1, contents=FULL, changed_at=NOON)
        assert await store.sheets.get(claim_id) == saved
        assert await store.sheets.get(other_id) == UNSAVED

    async def test_a_replacement_leaves_nothing_of_the_sheet_before(
        self, store: Store
    ) -> None:
        """A removed item stays removed, and a fact can be blank again."""
        claim_id = await store.reviewed_claim()
        await store.sheets.replace(claim_id, FULL, seen_revision=0, at=NOON)

        await store.sheets.replace(claim_id, SMALL, seen_revision=1, at=LATER)

        assert await store.sheets.get(claim_id) == SettlementSheet(
            revision=2, contents=SMALL, changed_at=LATER
        )

    async def test_an_old_revision_changes_nothing(self, store: Store) -> None:
        """The other tab's change would be lost without a word."""
        claim_id = await store.reviewed_claim()
        saved = await store.sheets.replace(claim_id, FULL, seen_revision=0, at=NOON)

        with pytest.raises(StaleSheetError):
            await store.sheets.replace(claim_id, SMALL, seen_revision=0, at=LATER)

        assert await store.sheets.get(claim_id) == saved

    async def test_what_is_stored_already_can_be_sent_again(self, store: Store) -> None:
        """A retry after a lost answer finds its own change, not a conflict."""
        claim_id = await store.reviewed_claim()
        saved = await store.sheets.replace(claim_id, FULL, seen_revision=0, at=NOON)

        again = await store.sheets.replace(claim_id, FULL, seen_revision=0, at=LATER)

        assert again == saved == await store.sheets.get(claim_id)

    async def test_of_two_changes_at_once_one_is_refused(self, store: Store) -> None:
        """Whichever wins, the other hears of it and can look again."""
        claim_id = await store.reviewed_claim()

        answers = await asyncio.gather(
            store.sheets.replace(claim_id, FULL, seen_revision=0, at=NOON),
            store.sheets.replace(claim_id, SMALL, seen_revision=0, at=NOON),
            return_exceptions=True,
        )

        (won,) = [a for a in answers if isinstance(a, SettlementSheet)]
        (lost,) = [a for a in answers if not isinstance(a, SettlementSheet)]
        assert isinstance(lost, StaleSheetError)
        assert await store.sheets.get(claim_id) == won

    async def test_only_a_reviewed_claim_has_a_sheet_to_change(
        self, store: Store
    ) -> None:
        """An Opened Claim has no reviewed values, and an unknown one has nothing."""
        opened = await store.claims.open(new_claim())

        for claim_id in (opened.id, ClaimId(uuid.uuid7())):
            with pytest.raises(NotReviewedError, match=str(claim_id)):
                await store.sheets.replace(claim_id, SMALL, seen_revision=0, at=NOON)
            assert await store.sheets.get(claim_id) == UNSAVED

    async def test_a_sheet_goes_with_its_claim(self, store: Store) -> None:
        """What is deleted is deleted: the items describe somebody's home."""
        claim_id = await store.reviewed_claim()
        await store.sheets.replace(claim_id, FULL, seen_revision=0, at=NOON)

        assert await store.claims.remove(
            claim_id, adjuster=ADJUSTER, opened_before=NOON + timedelta(days=1)
        )

        assert await store.sheets.get(claim_id) == UNSAVED


class TestInMemorySettlementSheets(SettlementSheetsContract):
    """The fake that every use-case test runs on."""

    @override
    @pytest.fixture
    def store(self) -> Store:
        """The fake, over the fake Claims."""
        claims = InMemoryClaims()
        return Store(claims=claims, sheets=InMemorySettlementSheets(claims))


@pytest.mark.integration
class TestPostgresSettlementSheets(SettlementSheetsContract):
    """The real adapter, on Postgres behind Floci's Data API."""

    @override
    @pytest.fixture
    def store(self, claims_database: DataApi) -> Store:
        """Both adapters on this test's own migrated database."""
        queries = load_queries(QUERIES)
        return Store(
            claims=PostgresClaims(database=claims_database, queries=queries),
            sheets=PostgresSettlementSheets(database=claims_database, queries=queries),
        )
