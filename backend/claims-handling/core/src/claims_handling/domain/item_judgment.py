"""The judgment on one Damaged Item: everything about it that isn't arithmetic."""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, override

from claims_handling.domain.errors import FieldProblem, InvalidInput

if TYPE_CHECKING:
    from claims_handling.domain.policy_clause import ClauseId
    from claims_handling.domain.settlement_sheet import DamagedItemId


class ItemOutcome(StrEnum):
    """Whether the Policy pays for a Damaged Item. Depreciation isn't an outcome."""

    COVERED = "covered"
    NOT_COVERED = "not_covered"
    UNDETERMINED = "undetermined"


class Coverage(StrEnum):
    """The side of the Policy an item falls under."""

    BUILDING = "a"
    CONTENTS = "b"


class ItemClass(StrEnum):
    """The kind of thing a Damaged Item is, which sets how fast it depreciates."""

    # Kitchen and laundry. A furnace is no appliance but HEATING_COOLING.
    APPLIANCE = "appliance"
    CARPET = "carpet"
    OUTDOOR_EQUIPMENT = "outdoor_equipment"
    # Water heaters too.
    HEATING_COOLING = "heating_cooling"
    # Cabinets, drywall, paint and trim.
    INTERIOR_FINISH = "interior_finish"
    HARD_FLOORING = "hard_flooring"
    # Wiring and plumbing too.
    STRUCTURE = "structure"
    FURNITURE = "furniture"
    ELECTRONICS = "electronics"
    CLOTHING_LINENS = "clothing_linens"
    OTHER_HOUSEHOLD = "other_household"
    CLEAN_UP = "clean_up"


class ItemCondition(StrEnum):
    """The state it was in before the flood, for its age."""

    BETTER = "better"
    AS_EXPECTED = "as_expected"
    WORSE = "worse"


class LimitGroup(StrEnum):
    """The items of Coverage B that one limit holds together."""

    NONE = "none"
    SPECIAL_LIMIT = "special_limit"
    TENANT_IMPROVEMENTS = "tenant_improvements"
    UNIT_INTERIOR = "unit_interior"


class NeededFact(StrEnum):
    """A fact that is missing and has a field on the sheet, by that field's name."""

    AGE = "age_years"
    BUILDING_TYPE = "building_type"
    OCCUPANCY = "occupancy"
    FULL_REPLACEMENT_COST = "full_replacement_cost_cents"
    BELOW_FLOOR_LIMITS = "below_floor_limits"
    COVERAGE_A_LIMIT = "coverage_a_limit_cents"
    COVERAGE_A_DEDUCTIBLE = "coverage_a_deductible_cents"
    COVERAGE_B_LIMIT = "coverage_b_limit_cents"
    COVERAGE_B_DEDUCTIBLE = "coverage_b_deductible_cents"


@dataclass(kw_only=True)
class InvalidItemJudgmentError(InvalidInput):
    """A judgment that contradicts itself or leaves out what its amount needs."""

    problems: tuple[FieldProblem, ...]

    @override
    def __str__(self) -> str:
        return f"{len(self.problems)} values of a judgment can't be accepted"

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        return self.problems


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemJudgment:
    """What the agent, or an Adjuster who edits it, says about one Damaged Item."""

    item_id: DamagedItemId
    outcome: ItemOutcome
    # None only where it isn't known, which a Covered item can't be.
    coverage: Coverage | None
    item_class: ItemClass | None
    condition: ItemCondition = ItemCondition.AS_EXPECTED
    # Without effect in Coverage A, which has no such groups.
    limit_group: LimitGroup = LimitGroup.NONE
    reason: str
    clauses: tuple[ClauseId, ...] = ()
    missing_facts: tuple[NeededFact, ...] = ()
    is_by_adjuster: bool = False
    # The Adjuster's own amount, in place of the calculated one.
    depreciation_cents: int | None = None

    def __post_init__(self) -> None:
        """Reject a Covered item without what its amount needs, and a model's amount."""
        problems: list[FieldProblem] = []
        if self.outcome is ItemOutcome.COVERED:
            if self.coverage is None:
                problems.append(FieldProblem(field="coverage", code="required"))
            if self.item_class is None and self.depreciation_cents is None:
                problems.append(FieldProblem(field="item_class", code="required"))
        if self.depreciation_cents is not None and not self.is_by_adjuster:
            problems.append(FieldProblem(field="depreciation_cents", code="forbidden"))
        if problems:
            raise InvalidItemJudgmentError(problems=tuple(problems))
