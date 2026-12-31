"""What holds for every settlement, whatever the items, judgments and facts."""

from dataclasses import replace
from fractions import Fraction
from typing import TYPE_CHECKING

from hypothesis import given
from hypothesis import strategies as st

from claims_handling.application import calculate_settlement
from claims_handling.domain import (
    BuildingType,
    ClaimFacts,
    Coverage,
    CoverageTerms,
    ItemClass,
    ItemCondition,
    ItemLocation,
    ItemOutcome,
    LimitGroup,
    Occupancy,
)

from .builders import damaged_item, judgment

if TYPE_CHECKING:
    from claims_handling.domain import (
        DamagedItem,
        ItemJudgment,
        SettlementCalculation,
    )

    type Judged = tuple[DamagedItem, ItemJudgment]

CENTS = st.integers(min_value=0, max_value=40_000_000)
MOST_DEPRECIATION = Fraction(80, 100)


@st.composite
def _judged_items(draw: st.DrawFn) -> Judged:
    item = damaged_item(
        item_id=draw(st.uuids()),
        location=draw(st.sampled_from(ItemLocation)),
        replacement_cost_cents=draw(st.integers(min_value=1, max_value=40_000_000)),
        age_years=draw(st.none() | st.integers(min_value=0, max_value=150)),
    )
    judged = judgment(
        item,
        outcome=draw(st.sampled_from(ItemOutcome)),
        coverage=draw(st.sampled_from(Coverage)),
        item_class=draw(st.sampled_from(ItemClass)),
        limit_group=draw(st.sampled_from(LimitGroup)),
    )
    return item, replace(
        judged,
        condition=draw(st.sampled_from(ItemCondition)),
        is_by_adjuster=draw(st.booleans()),
    )


CLAIMS = st.lists(_judged_items(), max_size=6, unique_by=lambda pair: pair[0].id)
TERMS = st.builds(
    CoverageTerms, limit_cents=st.none() | CENTS, deductible_cents=st.none() | CENTS
)
FACTS = st.builds(
    ClaimFacts,
    building_type=st.none() | st.sampled_from(BuildingType),
    occupancy=st.none() | st.sampled_from(Occupancy),
    full_replacement_cost_cents=st.none() | CENTS,
    building=TERMS,
    contents=TERMS,
)


def _calculate(claim: list[Judged], facts: ClaimFacts) -> SettlementCalculation:
    return calculate_settlement(
        [item for item, _ in claim], [judged for _, judged in claim], facts
    )


@given(claim=CLAIMS, facts=FACTS)
def test_every_cent_between_the_cost_and_the_payable_amount_is_explained(
    claim: list[Judged], facts: ClaimFacts
) -> None:
    """An Adjuster can follow the breakdown down, and it ends within the limit."""
    result = _calculate(claim, facts)

    for totals, terms in (
        (result.building, facts.building),
        (result.contents, facts.contents),
    ):
        taken = sum(cut.amount_cents for cut in totals.reductions)
        left = totals.replacement_cost_cents - totals.depreciation_cents - taken
        assert left >= 0
        assert all(cut.amount_cents > 0 for cut in totals.reductions)
        assert (totals.payable_cents is None) is bool(totals.missing_facts)
        if totals.payable_cents is not None:
            assert totals.payable_cents == left
            # A blank limit is only allowed where there is nothing to pay.
            assert left <= (0 if terms.limit_cents is None else terms.limit_cents)


@given(claim=CLAIMS, facts=FACTS, data=st.data())
def test_the_order_of_the_items_changes_nothing(
    claim: list[Judged], facts: ClaimFacts, data: st.DataObject
) -> None:
    """The model may judge them in any order, and shared limits still hold."""
    result = _calculate(claim, facts)
    shuffled = _calculate(data.draw(st.permutations(claim)), facts)

    assert (shuffled.building, shuffled.contents) == (result.building, result.contents)
    assert {item.item_id: item for item in shuffled.items} == {
        item.item_id: item for item in result.items
    }


@given(claim=CLAIMS, facts=FACTS)
def test_items_that_arent_covered_change_no_amount(
    claim: list[Judged], facts: ClaimFacts
) -> None:
    """A total leaves Undetermined items out; it doesn't count them as $0 or in full."""
    result = _calculate(claim, facts)
    covered = [
        pair
        for pair, settled in zip(claim, result.items, strict=True)
        if settled.outcome is ItemOutcome.COVERED
    ]

    without = _calculate(covered, facts)

    assert replace(result.building, left_out_items=0) == without.building
    assert replace(result.contents, left_out_items=0) == without.contents


@given(
    pair=_judged_items(),
    facts=FACTS,
    age=st.integers(min_value=0, max_value=100),
    more=st.integers(min_value=1, max_value=50),
)
def test_an_older_item_is_never_worth_more(
    pair: Judged, facts: ClaimFacts, age: int, more: int
) -> None:
    """And never less than a fifth of its replacement cost, however old."""
    item, judged = pair
    judged = replace(judged, outcome=ItemOutcome.COVERED)

    (now,) = _calculate([(replace(item, age_years=age), judged)], facts).items
    (later,) = _calculate([(replace(item, age_years=age + more), judged)], facts).items

    assert later.outcome is now.outcome
    if now.amount_cents is not None and later.amount_cents is not None:
        assert later.amount_cents <= now.amount_cents <= item.replacement_cost_cents
    if later.depreciation is not None and later.depreciation.rate is not None:
        assert 0 <= later.depreciation.rate.fraction <= MOST_DEPRECIATION
