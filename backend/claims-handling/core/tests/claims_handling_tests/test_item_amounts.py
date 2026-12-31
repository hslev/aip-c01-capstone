"""What one Damaged Item is worth: replacement cost or actual cash value.

Every expected amount is worked out by hand from the rules of #155 and #169.
"""

from dataclasses import replace
from fractions import Fraction
from typing import TYPE_CHECKING, Any

import pytest

from claims_handling.application import calculate_settlement
from claims_handling.domain import (
    BuildingType,
    Coverage,
    DepreciationRate,
    InvalidItemJudgmentError,
    InvalidSettlementCalculationError,
    ItemClass,
    ItemCondition,
    ItemLocation,
    ItemOutcome,
    NeededFact,
    Occupancy,
)

from .builders import FactChanges, claim_facts, damaged_item, judgment

if TYPE_CHECKING:
    from claims_handling.domain import (
        ClaimFacts,
        DamagedItem,
        ItemJudgment,
        SettledItem,
    )

SECOND_HOME = claim_facts(occupancy=Occupancy.SEASONAL_RESIDENCE)


def _settle(
    item: DamagedItem, judged: ItemJudgment, facts: ClaimFacts | None = None
) -> SettledItem:
    (settled,) = calculate_settlement([item], [judged], facts or claim_facts()).items
    return settled


def _contents(
    item: DamagedItem,
    item_class: ItemClass,
    condition: ItemCondition = ItemCondition.AS_EXPECTED,
) -> ItemJudgment:
    judged = judgment(item, coverage=Coverage.CONTENTS, item_class=item_class)
    return replace(judged, condition=condition)


@pytest.mark.parametrize(
    ("item_class", "depreciation"),
    [
        (ItemClass.APPLIANCE, 40_000),
        (ItemClass.CARPET, 50_000),
        (ItemClass.OUTDOOR_EQUIPMENT, 40_000),
        (ItemClass.HEATING_COOLING, 26_667),
        (ItemClass.INTERIOR_FINISH, 20_000),
        (ItemClass.HARD_FLOORING, 16_000),
        (ItemClass.STRUCTURE, 8_000),
        (ItemClass.FURNITURE, 40_000),
        (ItemClass.ELECTRONICS, 80_000),
        (ItemClass.CLOTHING_LINENS, 80_000),
        (ItemClass.OTHER_HOUSEHOLD, 40_000),
    ],
)
def test_an_item_class_loses_value_over_its_useful_life(
    item_class: ItemClass, depreciation: int
) -> None:
    """$1,000 at four years, in a second home, where every class is depreciated."""
    item = damaged_item(replacement_cost_cents=100_000, age_years=4)

    settled = _settle(item, judgment(item, item_class=item_class), SECOND_HOME)

    assert settled.depreciation is not None
    assert settled.depreciation.amount_cents == depreciation
    assert settled.amount_cents == 100_000 - depreciation


@pytest.mark.parametrize(
    ("age", "condition", "fraction"),
    [
        (3, ItemCondition.AS_EXPECTED, Fraction(3, 10)),
        (3, ItemCondition.BETTER, Fraction(2, 10)),
        (3, ItemCondition.WORSE, Fraction(4, 10)),
        (0, ItemCondition.BETTER, Fraction(0)),
        (0, ItemCondition.WORSE, Fraction(1, 10)),
        (8, ItemCondition.WORSE, Fraction(8, 10)),
        (9, ItemCondition.BETTER, Fraction(8, 10)),
        (150, ItemCondition.AS_EXPECTED, Fraction(8, 10)),
    ],
)
def test_condition_moves_the_rate_by_ten_points_between_none_and_80_percent(
    age: int, condition: ItemCondition, fraction: Fraction
) -> None:
    """A sofa lasts ten years; however old, a working one is worth something."""
    sofa = damaged_item(replacement_cost_cents=100_000, age_years=age)

    settled = _settle(sofa, _contents(sofa, ItemClass.FURNITURE, condition=condition))

    assert settled.depreciation is not None
    assert settled.depreciation.rate is not None
    assert settled.depreciation.rate.fraction == fraction
    assert settled.depreciation.amount_cents == 100_000 * fraction


@pytest.mark.parametrize(
    ("cost", "age", "item_class", "depreciation"),
    [
        # 12.5 cents: half a cent goes up.
        (100, 1, ItemClass.CARPET, 13),
        # 37.5 cents: up again, where rounding to even would agree by chance.
        (300, 1, ItemClass.CARPET, 38),
        # 62.5 cents, which rounding to even would make 62.
        (500, 1, ItemClass.CARPET, 63),
        # 33 1/3 %, not 33 % ($330.00) and not 33.33 % ($333.30).
        (100_000, 5, ItemClass.HEATING_COOLING, 33_333),
        # 66 2/3 %: 0.67 cents over.
        (100_000, 10, ItemClass.HEATING_COOLING, 66_667),
    ],
)
def test_depreciation_is_rounded_once_to_the_nearest_cent(
    cost: int, age: int, item_class: ItemClass, depreciation: int
) -> None:
    """The percentage stays exact, or a large item would be off by dollars."""
    item = damaged_item(replacement_cost_cents=cost, age_years=age)

    settled = _settle(item, _contents(item, item_class))

    assert settled.depreciation is not None
    assert settled.depreciation.amount_cents == depreciation


def test_a_calculated_rate_is_our_assumption_and_shows_how_it_was_made() -> None:
    """The clause says that it is depreciated, and never by how much."""
    sofa = damaged_item(age_years=3)

    settled = _settle(
        sofa, _contents(sofa, ItemClass.FURNITURE, condition=ItemCondition.WORSE)
    )

    assert settled.depreciation is not None
    assert settled.depreciation.is_our_assumption
    assert settled.depreciation.clause == "VII.R.4.e"
    assert settled.depreciation.rate == DepreciationRate(
        age_years=3, useful_life_years=10, condition_points=10
    )


def test_clean_up_never_loses_value() -> None:
    """It is work done after the flood, so it needs no age either."""
    work = damaged_item(replacement_cost_cents=90_000, age_years=None)

    for judged in (
        judgment(work, item_class=ItemClass.CLEAN_UP),
        _contents(work, ItemClass.CLEAN_UP),
    ):
        settled = _settle(work, judged, SECOND_HOME)

        assert (settled.depreciation, settled.amount_cents) == (None, 90_000)


@pytest.mark.parametrize(
    "facts",
    [
        # Exactly 80 % of $300,000.
        {"coverage_a_limit_cents": 24_000_000},
        # Far under 80 %, but there is no more to buy.
        {"full_replacement_cost_cents": 90_000_000},
        # At the maximum the replacement cost doesn't matter.
        {"full_replacement_cost_cents": None},
        {"building_type": BuildingType.CONDOMINIUM},
    ],
)
def test_a_well_insured_home_is_paid_without_depreciation(
    facts: FactChanges,
) -> None:
    """Each way of meeting the conditions counts."""
    wall = damaged_item(replacement_cost_cents=100_000, age_years=25)

    settled = _settle(wall, judgment(wall), claim_facts(**facts))

    assert (settled.depreciation, settled.amount_cents) == (None, 100_000)


@pytest.mark.parametrize(
    ("facts", "clause"),
    [
        ({"building_type": BuildingType.TWO_TO_FOUR_FAMILY}, "VII.R.4.b"),
        ({"occupancy": Occupancy.SEASONAL_RESIDENCE}, "VII.R.4.i"),
        ({"occupancy": Occupancy.TENANT_OCCUPIED}, "VII.R.4.i"),
        # One cent under 80 %.
        ({"coverage_a_limit_cents": 23_999_999}, "VII.R.4.a"),
        # One known reason is enough, whatever else is blank.
        (
            {
                "occupancy": Occupancy.SEASONAL_RESIDENCE,
                "full_replacement_cost_cents": None,
                "coverage_a_limit_cents": None,
            },
            "VII.R.4.i",
        ),
        ({"coverage_a_limit_cents": 10_000_000, "occupancy": None}, "VII.R.4.a"),
    ],
)
def test_any_other_house_is_paid_at_actual_cash_value(
    facts: FactChanges, clause: str
) -> None:
    """$1,000 of a 25-year-old wall that lasts 50 years, with the reason's clause."""
    wall = damaged_item(replacement_cost_cents=100_000, age_years=25)

    settled = _settle(wall, judgment(wall), claim_facts(**facts))

    assert settled.depreciation is not None
    assert (settled.amount_cents, settled.depreciation.clause) == (50_000, clause)


@pytest.mark.parametrize(
    ("item_class", "location", "clause"),
    [
        (ItemClass.APPLIANCE, ItemLocation.LIVING_AREA, "VII.R.4.f"),
        (ItemClass.CARPET, ItemLocation.LIVING_AREA, "VII.R.4.f"),
        (ItemClass.OUTDOOR_EQUIPMENT, ItemLocation.OUTSIDE, "VII.R.4.g"),
        (ItemClass.STRUCTURE, ItemLocation.DETACHED_GARAGE, "VII.R.4.d"),
    ],
)
def test_some_building_property_is_depreciated_in_every_house(
    item_class: ItemClass, location: ItemLocation, clause: str
) -> None:
    """Even a home paid at replacement cost gets less for its old refrigerator."""
    item = damaged_item(replacement_cost_cents=100_000, age_years=2, location=location)

    settled = _settle(item, judgment(item, item_class=item_class))

    assert settled.depreciation is not None
    assert settled.depreciation.amount_cents > 0
    assert settled.depreciation.clause == clause


@pytest.mark.parametrize(
    ("facts", "missing"),
    [
        ({"occupancy": None}, (NeededFact.OCCUPANCY,)),
        (
            {"coverage_a_limit_cents": 20_000_000, "full_replacement_cost_cents": None},
            (NeededFact.FULL_REPLACEMENT_COST,),
        ),
        ({"coverage_a_limit_cents": None}, (NeededFact.COVERAGE_A_LIMIT,)),
        (
            {"coverage_a_limit_cents": None, "full_replacement_cost_cents": None},
            (NeededFact.FULL_REPLACEMENT_COST, NeededFact.COVERAGE_A_LIMIT),
        ),
    ],
)
def test_a_covered_item_whose_amount_hangs_on_a_blank_fact_is_undetermined(
    facts: FactChanges, missing: tuple[NeededFact, ...]
) -> None:
    """It names every fact at once, as each new answer costs another run."""
    wall = damaged_item()
    judged = judgment(wall)

    settled = _settle(wall, judged, claim_facts(**facts))

    assert settled.outcome is ItemOutcome.UNDETERMINED
    assert settled.missing_facts == missing
    assert (settled.amount_cents, settled.depreciation) == (None, None)
    assert settled.judgment.reason == judged.reason
    assert settled.clauses == judged.clauses


def test_a_covered_item_without_an_age_is_undetermined() -> None:
    """A washer is certainly covered, but nobody can say for how much."""
    washer = damaged_item(age_years=None)

    settled = _settle(washer, _contents(washer, ItemClass.APPLIANCE))

    assert settled.outcome is ItemOutcome.UNDETERMINED
    assert settled.missing_facts == (NeededFact.AGE,)


def test_an_item_the_model_left_open_keeps_the_facts_it_asked_for() -> None:
    """Those are about coverage, which the calculation knows nothing about."""
    drywall = damaged_item(age_years=None)
    judged = replace(
        judgment(drywall, outcome=ItemOutcome.UNDETERMINED),
        missing_facts=(NeededFact.BELOW_FLOOR_LIMITS,),
    )

    settled = _settle(drywall, judged)

    assert settled.outcome is ItemOutcome.UNDETERMINED
    assert settled.missing_facts == (NeededFact.BELOW_FLOOR_LIMITS,)


def test_an_adjusters_depreciation_replaces_the_calculated_one() -> None:
    """They may know what a thing was worth without knowing its age or class."""
    washer = damaged_item(replacement_cost_cents=80_000, age_years=None)
    judged = replace(
        _contents(washer, ItemClass.APPLIANCE),
        item_class=None,
        is_by_adjuster=True,
        depreciation_cents=12_345,
    )

    settled = _settle(washer, judged)

    assert (settled.outcome, settled.amount_cents) == (ItemOutcome.COVERED, 67_655)
    assert settled.depreciation is not None
    assert not settled.depreciation.is_our_assumption
    assert settled.depreciation.clause == "VII.R.4.e"


@pytest.mark.parametrize("amount", [-1, 80_001])
def test_a_depreciation_beyond_the_item_is_refused(amount: int) -> None:
    """An item can't be worth less than nothing, or gain value."""
    washer = damaged_item(replacement_cost_cents=80_000)
    judged = replace(judgment(washer), is_by_adjuster=True, depreciation_cents=amount)

    with pytest.raises(InvalidSettlementCalculationError) as caught:
        _settle(washer, judged)

    (problem,) = caught.value.field_problems()
    assert (problem.field, problem.code) == (
        "judgments/0/depreciation_cents",
        "out_of_range",
    )


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"coverage": None}, ("coverage", "required")),
        ({"item_class": None}, ("item_class", "required")),
        ({"depreciation_cents": 1}, ("depreciation_cents", "forbidden")),
    ],
)
def test_a_judgment_that_cant_be_calculated_names_the_value(
    change: dict[str, Any], problem: tuple[str, str]
) -> None:
    """Above all, a model never supplies an amount."""
    with pytest.raises(InvalidItemJudgmentError) as caught:
        replace(judgment(damaged_item()), **change)

    (found,) = caught.value.field_problems()
    assert (found.field, found.code) == problem
    assert str(caught.value) == "1 values of a judgment can't be accepted"
