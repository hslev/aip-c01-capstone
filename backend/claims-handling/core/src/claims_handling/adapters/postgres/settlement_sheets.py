"""The ``SettlementSheets`` port over the Data API."""

from typing import TYPE_CHECKING
from uuid import UUID

from capstone_platform.data_api import Json
from claims_handling.adapters.postgres.translation import translated
from claims_handling.domain import (
    BelowFloorLimits,
    BuildingType,
    ClaimState,
    DamagedItem,
    DamagedItemId,
    ItemLocation,
    NotReviewedError,
    Occupancy,
    SettlementFacts,
    SettlementSheet,
    SheetContents,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from capstone_platform.data_api import DataApi, Row, SqlExecutor
    from claims_handling.domain import ClaimId


class PostgresSettlementSheets:
    """Implements ``SettlementSheets`` with ``queries/settlement_sheets.sql``."""

    def __init__(self, *, database: DataApi, queries: Mapping[str, str]) -> None:
        """Take the client and the queries, both built once per cold start."""
        self._database = database
        self._queries = queries

    async def get(self, claim_id: ClaimId) -> SettlementSheet:
        """The stored sheet, or an unsaved one."""
        with translated():
            return await self._find(self._database, claim_id)

    async def replace(
        self,
        claim_id: ClaimId,
        contents: SheetContents,
        *,
        seen_revision: int,
        at: datetime,
    ) -> SettlementSheet:
        """Lock the Claim, then read and write: of two, the second sees the first.

        The Claim and not the sheet, because its state must hold still too, and the
        first save has no sheet to lock. The sheet is read by a statement of its own:
        one that waited for the lock would still see the sheet from before.
        """
        with translated():
            async with self._database.transaction() as transaction:
                claims = await transaction.execute(
                    self._queries["lock_claim_state"], {"claim_id": claim_id}
                )
                if [row["state"] for row in claims] != [ClaimState.REVIEWED.value]:
                    raise NotReviewedError(claim_id=claim_id)
                before = await self._find(transaction, claim_id)
                sheet = before.replaced(
                    claim_id, contents, seen_revision=seen_revision, at=at
                )
                if sheet is not before:
                    await transaction.execute(
                        self._queries["store_settlement_sheet"],
                        {
                            "claim_id": claim_id,
                            "revision": sheet.revision,
                            "items": Json(value=[_to_json(i) for i in contents.items]),
                            "facts": Json(value=_facts_to_json(contents.facts)),
                            "at": at,
                        },
                    )
        return sheet

    async def _find(self, executor: SqlExecutor, claim_id: ClaimId) -> SettlementSheet:
        rows = await executor.execute(
            self._queries["find_settlement_sheet"], {"claim_id": claim_id}
        )
        return _to_sheet(rows[0]) if rows else SettlementSheet.unsaved()


# Spelled out key by key: these names are in the database, so renaming an attribute
# must not rename them.
def _to_json(item: DamagedItem) -> dict[str, str | int | None]:
    return {
        "id": str(item.id),
        "description": item.description,
        "location": item.location.value,
        "replacement_cost_cents": item.replacement_cost_cents,
        "age_years": item.age_years,
        "condition_note": item.condition_note,
    }


def _facts_to_json(facts: SettlementFacts) -> dict[str, str | int | None]:
    return {
        "full_replacement_cost_cents": facts.full_replacement_cost_cents,
        "below_floor_limits": facts.below_floor_limits.value,
        "coverage_a_limit_cents": facts.coverage_a_limit_cents,
        "coverage_a_deductible_cents": facts.coverage_a_deductible_cents,
        "coverage_b_limit_cents": facts.coverage_b_limit_cents,
        "coverage_b_deductible_cents": facts.coverage_b_deductible_cents,
        "building_type": facts.building_type,
        "occupancy": facts.occupancy,
    }


def _to_sheet(row: Row) -> SettlementSheet:
    facts = row["facts"]
    return SettlementSheet(
        revision=row["revision"],
        contents=SheetContents(
            items=tuple(
                DamagedItem(
                    id=DamagedItemId(UUID(item["id"])),
                    description=item["description"],
                    location=ItemLocation(item["location"]),
                    replacement_cost_cents=item["replacement_cost_cents"],
                    age_years=item["age_years"],
                    condition_note=item["condition_note"],
                )
                for item in row["items"]
            ),
            facts=SettlementFacts(
                full_replacement_cost_cents=facts["full_replacement_cost_cents"],
                below_floor_limits=BelowFloorLimits(facts["below_floor_limits"]),
                coverage_a_limit_cents=facts["coverage_a_limit_cents"],
                coverage_a_deductible_cents=facts["coverage_a_deductible_cents"],
                coverage_b_limit_cents=facts["coverage_b_limit_cents"],
                coverage_b_deductible_cents=facts["coverage_b_deductible_cents"],
                building_type=None
                if facts["building_type"] is None
                else BuildingType(facts["building_type"]),
                occupancy=None
                if facts["occupancy"] is None
                else Occupancy(facts["occupancy"]),
            ),
        ),
        changed_at=row["changed_at"],
    )
