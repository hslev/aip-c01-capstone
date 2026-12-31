"""What the calculation needs to know about a Claim, from the Review and the sheet."""

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from claims_handling.domain.field_definition import FieldKey
from claims_handling.domain.settlement_sheet import BuildingType, Occupancy

if TYPE_CHECKING:
    from collections.abc import Iterable

    from claims_handling.domain.review import ReviewedField
    from claims_handling.domain.settlement_sheet import SettlementFacts


@dataclass(frozen=True, slots=True, kw_only=True)
class CoverageTerms:
    """What the Claimant bought on one side; None is unknown, never $0."""

    limit_cents: int | None
    deductible_cents: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimFacts:
    """What is known of the building and its coverage, whoever said it."""

    building_type: BuildingType | None
    occupancy: Occupancy | None
    full_replacement_cost_cents: int | None
    building: CoverageTerms
    contents: CoverageTerms

    @classmethod
    def of(
        cls, facts: SettlementFacts, reviewed: Iterable[ReviewedField]
    ) -> ClaimFacts:
        """The reviewed value where there is one, and else the Adjuster's fact."""
        values = {field.key: field.value for field in reviewed}

        def cents(key: FieldKey, fact: int | None) -> int | None:
            value = values.get(key)
            return fact if value is None else int(Decimal(value) * 100)

        building_type = values.get(FieldKey.BUILDING_TYPE)
        occupancy = values.get(FieldKey.OCCUPANCY)
        return cls(
            building_type=facts.building_type
            if building_type is None
            else BuildingType(building_type),
            occupancy=facts.occupancy if occupancy is None else Occupancy(occupancy),
            full_replacement_cost_cents=facts.full_replacement_cost_cents,
            building=CoverageTerms(
                limit_cents=cents(
                    FieldKey.COVERAGE_A_AMOUNT_OF_COVERAGE, facts.coverage_a_limit_cents
                ),
                deductible_cents=cents(
                    FieldKey.COVERAGE_A_DEDUCTIBLE, facts.coverage_a_deductible_cents
                ),
            ),
            contents=CoverageTerms(
                limit_cents=cents(
                    FieldKey.COVERAGE_B_AMOUNT_OF_COVERAGE, facts.coverage_b_limit_cents
                ),
                deductible_cents=cents(
                    FieldKey.COVERAGE_B_DEDUCTIBLE, facts.coverage_b_deductible_cents
                ),
            ),
        )
