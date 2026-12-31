"""What one Covered item is worth: its replacement cost or its actual cash value."""

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

from claims_handling.domain.item_judgment import (
    Coverage,
    ItemClass,
    ItemCondition,
    NeededFact,
)
from claims_handling.domain.payout_rule import (
    INSURED_TO_VALUE_PERCENT,
    MAX_BUILDING_LIMIT_CENTS,
    PayoutRule,
)
from claims_handling.domain.settlement_sheet import (
    BuildingType,
    ItemLocation,
    Occupancy,
)

if TYPE_CHECKING:
    from claims_handling.domain.claim_facts import ClaimFacts
    from claims_handling.domain.item_judgment import ItemJudgment
    from claims_handling.domain.policy_clause import ClauseId
    from claims_handling.domain.settlement_sheet import DamagedItem

# Our own assumptions, as are the next two: neither the Policy nor FEMA has a table.
# None for work, which doesn't age.
USEFUL_LIFE_YEARS: dict[ItemClass, int | None] = {
    ItemClass.APPLIANCE: 10,
    ItemClass.CARPET: 8,
    ItemClass.OUTDOOR_EQUIPMENT: 10,
    ItemClass.HEATING_COOLING: 15,
    ItemClass.INTERIOR_FINISH: 20,
    ItemClass.HARD_FLOORING: 25,
    ItemClass.STRUCTURE: 50,
    ItemClass.FURNITURE: 10,
    ItemClass.ELECTRONICS: 5,
    ItemClass.CLOTHING_LINENS: 5,
    ItemClass.OTHER_HOUSEHOLD: 10,
    ItemClass.CLEAN_UP: None,
}
_CONDITION_POINTS = {
    ItemCondition.BETTER: -10,
    ItemCondition.AS_EXPECTED: 0,
    ItemCondition.WORSE: 10,
}
_MOST_DEPRECIATION = Fraction(80, 100)

_ALWAYS_DEPRECIATED = {
    ItemClass.APPLIANCE: PayoutRule.APPLIANCE_OR_CARPET,
    ItemClass.CARPET: PayoutRule.APPLIANCE_OR_CARPET,
    ItemClass.OUTDOOR_EQUIPMENT: PayoutRule.OUTDOOR_EQUIPMENT,
}
# The building types that rule replacement cost out.
_NOT_ONE_HOME = {
    BuildingType.TWO_TO_FOUR_FAMILY: PayoutRule.TWO_TO_FOUR_FAMILY,
    BuildingType.MULTI_FAMILY: PayoutRule.NOT_SINGLE_FAMILY,
    BuildingType.NON_RESIDENTIAL: PayoutRule.NOT_SINGLE_FAMILY,
}


def round_half_up(cents: Fraction) -> int:
    """To the nearest cent; half a cent goes up. For amounts from $0."""
    return int(cents + Fraction(1, 2))


@dataclass(frozen=True, slots=True, kw_only=True)
class DepreciationRate:
    """How a rate came about. Our assumption, so no clause is cited for it."""

    age_years: int
    useful_life_years: int
    # Percentage points: 10 more for worse condition, 10 fewer for better.
    condition_points: int

    @property
    def fraction(self) -> Fraction:
        """The part of the value that is gone, exact and never rounded."""
        used_up = Fraction(self.age_years, self.useful_life_years)
        rate = used_up + Fraction(self.condition_points, 100)
        return min(max(rate, Fraction(0)), _MOST_DEPRECIATION)


@dataclass(frozen=True, slots=True, kw_only=True)
class Depreciation:
    """What an item had lost in value before the flood."""

    amount_cents: int
    # Why it is depreciated at all. None where only the Adjuster says so.
    clause: ClauseId | None
    # None for an amount the Adjuster gave.
    rate: DepreciationRate | None

    @property
    def is_our_assumption(self) -> bool:
        """Whether it was calculated from our own useful lives."""
        return self.rate is not None


def is_insured_to_value(facts: ClaimFacts) -> bool | None:
    """Whether the building limit is high enough for replacement cost.

    None when that hangs on a blank fact.
    """
    limit, full_cost = facts.building.limit_cents, facts.full_replacement_cost_cents
    if limit is None:
        return None
    if limit >= MAX_BUILDING_LIMIT_CENTS:
        return True
    if full_cost is None:
        return None
    return limit * 100 >= full_cost * INSURED_TO_VALUE_PERCENT


def _rule_of_house(facts: ClaimFacts) -> PayoutRule | None:
    """Why this house isn't paid at replacement cost, as far as is known."""
    if facts.building_type in _NOT_ONE_HOME:
        return _NOT_ONE_HOME[facts.building_type]
    if facts.occupancy not in {None, Occupancy.PRINCIPAL_RESIDENCE}:
        return PayoutRule.NOT_PRINCIPAL_RESIDENCE
    if is_insured_to_value(facts) is False:
        return PayoutRule.UNDERINSURED
    return None


def _rule_of_actual_cash_value(
    item: DamagedItem, judgment: ItemJudgment, facts: ClaimFacts
) -> PayoutRule | None:
    if judgment.coverage is Coverage.CONTENTS:
        return PayoutRule.PERSONAL_PROPERTY
    if item.location is ItemLocation.DETACHED_GARAGE:
        return PayoutRule.DETACHED_GARAGE
    if judgment.item_class in _ALWAYS_DEPRECIATED:
        return _ALWAYS_DEPRECIATED[judgment.item_class]
    return _rule_of_house(facts)


def _blanks_of_house(facts: ClaimFacts) -> set[NeededFact]:
    """The blank facts that replacement cost could still hang on."""
    limit = facts.building.limit_cents
    blanks = {
        NeededFact.BUILDING_TYPE: facts.building_type is None,
        NeededFact.OCCUPANCY: facts.occupancy is None,
        NeededFact.COVERAGE_A_LIMIT: limit is None,
        # At the most one can buy, it doesn't matter.
        NeededFact.FULL_REPLACEMENT_COST: facts.full_replacement_cost_cents is None
        and is_insured_to_value(facts) is None,
    }
    return {fact for fact, is_blank in blanks.items() if is_blank}


def depreciate(
    item: DamagedItem, judgment: ItemJudgment, facts: ClaimFacts
) -> Depreciation | set[NeededFact] | None:
    """What comes off a Covered item; None if it is paid at replacement cost.

    A set names the blank facts without which nobody can say.
    """
    rule = _rule_of_actual_cash_value(item, judgment, facts)
    clause = None if rule is None else rule.clause
    if judgment.depreciation_cents is not None:
        return Depreciation(
            amount_cents=judgment.depreciation_cents, clause=clause, rate=None
        )
    life = (
        None if judgment.item_class is None else USEFUL_LIFE_YEARS[judgment.item_class]
    )
    if life is None:
        return None
    missing: set[NeededFact] = set() if rule is not None else _blanks_of_house(facts)
    if rule is None and not missing:
        return None
    if item.age_years is None:
        missing.add(NeededFact.AGE)
    if missing or item.age_years is None:
        return missing
    rate = DepreciationRate(
        age_years=item.age_years,
        useful_life_years=life,
        condition_points=_CONDITION_POINTS[judgment.condition],
    )
    return Depreciation(
        amount_cents=round_half_up(item.replacement_cost_cents * rate.fraction),
        clause=clause,
        rate=rate,
    )
