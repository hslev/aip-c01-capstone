"""What the Policy pays for judged Damaged Items, with a clause for every reduction.

Every expected amount is worked out by hand from the rules of #155 and #169.
"""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from claims_handling.application import calculate_settlement
from claims_handling.domain import (
    BLANK_FACTS,
    BuildingType,
    ClaimFacts,
    Coverage,
    CoverageTerms,
    DecidedBy,
    Decision,
    FieldKey,
    InvalidSettlementCalculationError,
    ItemClass,
    ItemLocation,
    ItemOutcome,
    LimitGroup,
    NeededFact,
    Occupancy,
    ReviewedField,
    SettlementWarning,
    ValueOrigin,
)

from .builders import FactChanges, claim_facts, damaged_item, judgment

if TYPE_CHECKING:
    from claims_handling.domain import (
        CoverageTotals,
        DamagedItem,
        ItemJudgment,
        SettlementCalculation,
    )


def _reductions(totals: CoverageTotals) -> list[tuple[str, int]]:
    return [(cut.clause, cut.amount_cents) for cut in totals.reductions]


def _payable(result: SettlementCalculation) -> tuple[int | None, ...]:
    return (
        result.building.payable_cents,
        result.contents.payable_cents,
        result.payable_cents,
    )


def _new(cents: int, location: ItemLocation = ItemLocation.LIVING_AREA) -> DamagedItem:
    """An item bought just before the flood, so that nothing is depreciated."""
    return damaged_item(replacement_cost_cents=cents, age_years=0, location=location)


def _contents(item: DamagedItem, group: LimitGroup = LimitGroup.NONE) -> ItemJudgment:
    return judgment(
        item,
        coverage=Coverage.CONTENTS,
        item_class=ItemClass.OTHER_HOUSEHOLD,
        limit_group=group,
    )


def test_an_insured_home_is_paid_at_replacement_cost_less_one_deductible() -> None:
    """The everyday case: age doesn't matter, and two items share one deductible."""
    wall = damaged_item(replacement_cost_cents=1_000_000, age_years=None)
    stairs = damaged_item(replacement_cost_cents=500_000, age_years=40)

    result = calculate_settlement(
        [wall, stairs], [judgment(wall), judgment(stairs)], claim_facts()
    )

    assert [item.outcome for item in result.items] == [ItemOutcome.COVERED] * 2
    assert [item.amount_cents for item in result.items] == [1_000_000, 500_000]
    assert _reductions(result.building) == [("VI.A", 200_000)]
    assert _payable(result) == (1_300_000, 0, 1_300_000)


def test_valuables_share_one_limit_before_the_deductible() -> None:
    """Capping after the deductible would pay $2,500 here instead of $2,300.

    A ring of $2,000 and a painting of $3,000, five years old: $1,000 and $1,500 are
    left. A new watch of $700 makes that $3,200, so $700 is over the limit. With a new
    $800 sofa: $2,500 + $800 - $1,000 = $2,300.
    """
    ring = damaged_item(replacement_cost_cents=200_000, age_years=5)
    painting = damaged_item(replacement_cost_cents=300_000, age_years=5)
    watch, sofa = _new(70_000), _new(80_000)
    group = LimitGroup.SPECIAL_LIMIT

    totals = calculate_settlement(
        [ring, painting, watch, sofa],
        [
            _contents(ring, group),
            _contents(painting, group),
            _contents(watch, group),
            _contents(sofa),
        ],
        claim_facts(),
    ).contents

    assert (totals.replacement_cost_cents, totals.depreciation_cents) == (
        650_000,
        250_000,
    )
    assert (_reductions(totals), totals.payable_cents) == (
        [("III.B.8", 70_000), ("VI.A", 100_000)],
        230_000,
    )


@pytest.mark.parametrize(
    ("group", "clause"),
    [
        (LimitGroup.TENANT_IMPROVEMENTS, "III.B.6"),
        (LimitGroup.UNIT_INTERIOR, "III.B.7"),
    ],
)
@pytest.mark.parametrize(
    ("limit", "over", "payable"),
    [
        # 10 % of $50,000 is $5,000.
        (5_000_000, 100_000, 400_000),
        # 10 % of $50,000.05 is 500,000.5 cents: half a cent goes up.
        (5_000_005, 99_999, 400_001),
        (5_000_004, 100_000, 400_000),
        # Exactly the cap, so nothing is taken off.
        (6_000_000, 0, 500_000),
    ],
)
def test_improvements_and_a_units_interior_are_paid_up_to_a_tenth_of_the_limit(
    group: LimitGroup, clause: str, limit: int, over: int, payable: int
) -> None:
    """$6,000 of a tenant's or unit owner's walls, less the $1,000 deductible."""
    walls = [_new(400_000), _new(200_000)]

    totals = calculate_settlement(
        walls,
        [_contents(wall, group) for wall in walls],
        claim_facts(coverage_b_limit_cents=limit),
    ).contents

    capped = [(clause, over)] if over else []
    assert _reductions(totals) == [*capped, ("VI.A", 100_000)]
    assert totals.payable_cents == payable


def test_a_detached_garage_is_paid_up_to_a_tenth_of_the_building_limit() -> None:
    """The agent doesn't have to say so: where the item was decides it.

    10 % of $80,000 is $8,000. A new garage door and wall of $9,500 lose $1,500, the
    house's $3,000 isn't capped, and the mower in the garage is contents.
    """
    door = _new(450_000, ItemLocation.DETACHED_GARAGE)
    wall = _new(500_000, ItemLocation.DETACHED_GARAGE)
    house = _new(300_000)
    mower = _new(400_000, ItemLocation.DETACHED_GARAGE)

    result = calculate_settlement(
        [door, wall, house, mower],
        [judgment(door), judgment(wall), judgment(house), _contents(mower)],
        claim_facts(coverage_a_limit_cents=8_000_000),
    )

    assert _reductions(result.building) == [("III.A.3", 150_000), ("VI.A", 200_000)]
    assert _payable(result) == (900_000, 300_000, 1_200_000)


def test_the_deductible_comes_off_before_the_coverage_limit() -> None:
    """FEMA's own example: $110,000 of loss, $5,000 deductible, $100,000 limit."""
    house = _new(11_000_000)

    totals = calculate_settlement(
        [house],
        [judgment(house)],
        claim_facts(
            coverage_a_limit_cents=10_000_000,
            coverage_a_deductible_cents=500_000,
            full_replacement_cost_cents=12_000_000,
        ),
    ).building

    assert (_reductions(totals), totals.payable_cents) == (
        [("VI.A", 500_000), ("VI.A", 500_000)],
        10_000_000,
    )
    assert [cut.bound_cents for cut in totals.reductions] == [500_000, 10_000_000]


def test_a_deductible_larger_than_the_loss_pays_nothing() -> None:
    """The other coverage has its own deductible, so it isn't touched."""
    lamp, wall = _new(40_000), _new(1_000_000)

    result = calculate_settlement(
        [lamp, wall], [_contents(lamp), judgment(wall)], claim_facts()
    )

    assert _reductions(result.contents) == [("VI.A", 40_000)]
    assert _payable(result) == (800_000, 0, 800_000)


def test_a_deductible_and_a_limit_stated_as_0_count_as_said() -> None:
    """$0 is an answer: no deductible, and no contents coverage at all."""
    wall, lamp = _new(100_000), _new(40_000)

    result = calculate_settlement(
        [wall, lamp],
        [judgment(wall), _contents(lamp)],
        claim_facts(
            coverage_a_deductible_cents=0,
            coverage_b_deductible_cents=0,
            coverage_b_limit_cents=0,
        ),
    )

    assert _payable(result) == (100_000, 0, 100_000)
    assert _reductions(result.contents) == [("VI.A", 40_000)]


@pytest.mark.parametrize(
    ("facts", "missing", "reductions"),
    [
        (
            {"coverage_b_limit_cents": None},
            (NeededFact.COVERAGE_B_LIMIT,),
            [("III.B.8", 50_000), ("VI.A", 100_000)],
        ),
        (
            {"coverage_b_deductible_cents": None},
            (NeededFact.COVERAGE_B_DEDUCTIBLE,),
            [("III.B.8", 50_000)],
        ),
        (
            {"coverage_b_limit_cents": None, "coverage_b_deductible_cents": None},
            (NeededFact.COVERAGE_B_LIMIT, NeededFact.COVERAGE_B_DEDUCTIBLE),
            [("III.B.8", 50_000)],
        ),
    ],
)
def test_a_blank_limit_or_deductible_leaves_the_total_open(
    facts: FactChanges,
    missing: tuple[NeededFact, ...],
    reductions: list[tuple[str, int]],
) -> None:
    """Never "no coverage" and never $0. The items themselves stay Covered."""
    ring = _new(300_000)

    result = calculate_settlement(
        [ring], [_contents(ring, LimitGroup.SPECIAL_LIMIT)], claim_facts(**facts)
    )

    assert result.items[0].outcome is ItemOutcome.COVERED
    assert result.contents.missing_facts == missing
    assert _reductions(result.contents) == reductions
    assert result.contents.payable_cents is None
    assert result.payable_cents is None


def test_a_tenth_of_a_blank_limit_stops_the_total_at_that_cap() -> None:
    """The deductible comes off what the cap leaves, so it can't be shown yet."""
    wall = _new(300_000)

    totals = calculate_settlement(
        [wall],
        [_contents(wall, LimitGroup.UNIT_INTERIOR)],
        claim_facts(coverage_b_limit_cents=None),
    ).contents

    assert totals.missing_facts == (NeededFact.COVERAGE_B_LIMIT,)
    assert (totals.reductions, totals.payable_cents) == ((), None)


def test_a_coverage_without_covered_items_needs_no_limit() -> None:
    """A Claim for the building alone has a total, though nobody typed a limit for B."""
    wall = _new(300_000)

    result = calculate_settlement(
        [wall],
        [judgment(wall)],
        claim_facts(coverage_b_limit_cents=None, coverage_b_deductible_cents=None),
    )

    assert result.contents.missing_facts == ()
    assert _payable(result) == (100_000, 0, 100_000)


def test_totals_say_how_many_items_they_leave_out() -> None:
    """A partial total must not be taken for the final one."""
    wall, washer, carpet, fence = (
        _new(500_000),
        damaged_item(age_years=None),
        _new(90_000),
        _new(100_000),
    )

    result = calculate_settlement(
        [wall, washer, carpet, fence],
        [
            judgment(wall),
            _contents(washer),
            # Building or contents depends on the floor under it.
            judgment(carpet, outcome=ItemOutcome.UNDETERMINED, coverage=None),
            judgment(fence, outcome=ItemOutcome.NOT_COVERED),
        ],
        claim_facts(),
    )

    left_out = (result.building.left_out_items, result.contents.left_out_items)
    assert (left_out, result.left_out_items) == ((0, 1), 2)
    assert _payable(result) == (300_000, 0, 300_000)
    assert result.items[3].amount_cents is None


@pytest.mark.parametrize(
    "building_type", [BuildingType.MULTI_FAMILY, BuildingType.NON_RESIDENTIAL]
)
def test_a_building_the_policy_doesnt_insure_is_not_covered_by_rule(
    building_type: BuildingType,
) -> None:
    """The renter's contents there still are, and the agent's reason isn't lost."""
    wall, sofa = _new(500_000), _new(300_000)
    judged = judgment(wall)

    result = calculate_settlement(
        [wall, sofa],
        [judged, _contents(sofa)],
        claim_facts(building_type=building_type),
    )

    by_rule, by_agent = result.items
    assert by_rule.outcome is ItemOutcome.NOT_COVERED
    assert by_rule.clauses == ("I.A",)
    assert by_rule.decided_by is DecidedBy.RULE
    assert by_rule.judgment == judged
    assert by_agent.decided_by is DecidedBy.AGENT
    assert _payable(result) == (0, 200_000, 200_000)


def test_an_adjusters_edit_beats_the_uninsured_building_rule() -> None:
    """They may know that the box on the form is wrong. It is still depreciated."""
    wall = damaged_item(replacement_cost_cents=1_000_000, age_years=25)

    result = calculate_settlement(
        [wall],
        [replace(judgment(wall), is_by_adjuster=True)],
        claim_facts(building_type=BuildingType.MULTI_FAMILY),
    )

    (item,) = result.items
    assert (item.outcome, item.decided_by) == (ItemOutcome.COVERED, DecidedBy.ADJUSTER)
    assert item.depreciation is not None
    assert item.depreciation.clause == "VII.R.4.c"
    assert _payable(result) == (300_000, 0, 300_000)


@pytest.mark.parametrize("outcome", list(ItemOutcome))
def test_building_items_wait_for_a_blank_building_type(outcome: ItemOutcome) -> None:
    """Nobody can say yet whether the Policy insures the building at all."""
    fridge, sofa = damaged_item(age_years=None), _new(300_000)
    judged = judgment(fridge, item_class=ItemClass.APPLIANCE, outcome=outcome)

    result = calculate_settlement(
        [fridge, sofa], [judged, _contents(sofa)], claim_facts(building_type=None)
    )

    waiting, contents = result.items
    assert waiting.outcome is ItemOutcome.UNDETERMINED
    assert NeededFact.BUILDING_TYPE in waiting.missing_facts
    assert (NeededFact.AGE in waiting.missing_facts) is (outcome is ItemOutcome.COVERED)
    assert waiting.clauses == judged.clauses
    assert contents.outcome is ItemOutcome.COVERED


@pytest.mark.parametrize(
    ("facts", "warnings"),
    [
        ({}, ()),
        ({"coverage_a_limit_cents": 23_999_999}, (SettlementWarning.UNDERINSURED,)),
        # The clause speaks of any dwelling, a second home included.
        (
            {
                "coverage_a_limit_cents": 23_999_999,
                "occupancy": Occupancy.SEASONAL_RESIDENCE,
            },
            (SettlementWarning.UNDERINSURED,),
        ),
        (
            {
                "coverage_a_limit_cents": 23_999_999,
                "building_type": BuildingType.CONDOMINIUM,
            },
            (
                SettlementWarning.CONDOMINIUM_AS_ONE_UNIT,
                SettlementWarning.UNDERINSURED,
            ),
        ),
        # No dwelling, no building coverage, or nothing known to compare with.
        (
            {
                "coverage_a_limit_cents": 23_999_999,
                "building_type": BuildingType.MULTI_FAMILY,
            },
            (),
        ),
        ({"coverage_a_limit_cents": 0}, ()),
        ({"coverage_a_limit_cents": None}, ()),
    ],
)
def test_what_the_calculation_simplifies_comes_with_a_warning(
    facts: FactChanges, warnings: tuple[SettlementWarning, ...]
) -> None:
    """The proportional rule may pay more, and a condominium may be a whole building."""
    assert calculate_settlement([], [], claim_facts(**facts)).warnings == warnings


def test_judgments_have_to_match_the_items_one_to_one() -> None:
    """A skipped or invented item would make the total wrong without a word."""
    judged, skipped, unknown = _new(1), _new(1), _new(1)

    with pytest.raises(InvalidSettlementCalculationError) as caught:
        calculate_settlement(
            [judged, skipped],
            [judgment(judged), judgment(unknown), judgment(judged)],
            claim_facts(),
        )

    assert [(p.field, p.code) for p in caught.value.field_problems()] == [
        ("items/1", "unjudged"),
        ("judgments/1/item_id", "unknown"),
        ("judgments/2/item_id", "duplicate"),
    ]
    assert str(caught.value) == "3 problems with the judgments of the Damaged Items"


def _reviewed(key: FieldKey, value: str | None) -> ReviewedField:
    return ReviewedField(
        key=key, decision=Decision.ACCEPT, value=value, origin=ValueOrigin.EXTRACTION
    )


def test_the_adjusters_facts_fill_the_gaps_of_the_review() -> None:
    """A field the Review left blank isn't an answer, but a reviewed $0 is."""
    facts = replace(
        BLANK_FACTS,
        coverage_b_limit_cents=5_000_000,
        full_replacement_cost_cents=30_000_000,
        occupancy=Occupancy.TENANT_OCCUPIED,
    )

    known = ClaimFacts.of(
        facts,
        reviewed=[
            _reviewed(FieldKey.BUILDING_TYPE, "condominium"),
            _reviewed(FieldKey.OCCUPANCY, None),
            _reviewed(FieldKey.COVERAGE_A_AMOUNT_OF_COVERAGE, "80000.29"),
            _reviewed(FieldKey.COVERAGE_A_DEDUCTIBLE, "0.00"),
            _reviewed(FieldKey.COVERAGE_B_AMOUNT_OF_COVERAGE, None),
        ],
    )

    assert known == ClaimFacts(
        building_type=BuildingType.CONDOMINIUM,
        occupancy=Occupancy.TENANT_OCCUPIED,
        full_replacement_cost_cents=30_000_000,
        building=CoverageTerms(limit_cents=8_000_029, deductible_cents=0),
        contents=CoverageTerms(limit_cents=5_000_000, deductible_cents=None),
    )


def test_what_the_claimant_claimed_changes_nothing() -> None:
    """The model sees the breakdown, and must not learn the claimed totals from it."""
    claimed = [
        _reviewed(FieldKey.COVERAGE_A_AMOUNT_CLAIMED, "123.45"),
        _reviewed(FieldKey.NET_AMOUNT_CLAIMED, "123.45"),
    ]

    assert ClaimFacts.of(BLANK_FACTS, claimed) == ClaimFacts.of(BLANK_FACTS, ())
