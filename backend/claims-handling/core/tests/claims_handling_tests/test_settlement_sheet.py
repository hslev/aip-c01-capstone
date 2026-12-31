"""What an Adjuster can list on a settlement sheet, and when it may be replaced."""

import uuid
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import pytest

from claims_handling.domain import (
    BLANK_FACTS,
    FIELD_DEFINITIONS,
    MAX_AMOUNT_CENTS,
    BelowFloorLimits,
    BuildingType,
    ClaimId,
    Decision,
    FieldKey,
    InvalidDamagedItemError,
    InvalidSettlementFactsError,
    InvalidSettlementSheetError,
    ItemLocation,
    Occupancy,
    ReviewedField,
    SettlementFacts,
    SettlementSheet,
    SheetContents,
    StaleSheetError,
    ValueOrigin,
    refuse_reviewed_facts,
)

from .builders import NOON, damaged_item

if TYPE_CHECKING:
    from claims_handling.domain import InvalidInput


def _problems(error: InvalidInput) -> list[tuple[str, str]]:
    return [(problem.field, problem.code) for problem in error.field_problems()]


def test_an_item_needs_no_age_or_condition() -> None:
    """The Adjuster can start before they know everything."""
    item = replace(damaged_item(), age_years=None, condition_note=None)

    assert (item.age_years, item.condition_note) == (None, None)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"description": " \n"}, ("description", "required")),
        ({"description": "x" * 301}, ("description", "too_long")),
        ({"description": "Fri\0dge"}, ("description", "unparsable")),
        ({"replacement_cost_cents": 0}, ("replacement_cost_cents", "out_of_range")),
        (
            {"replacement_cost_cents": 1_000_000_001},
            ("replacement_cost_cents", "out_of_range"),
        ),
        ({"age_years": -1}, ("age_years", "out_of_range")),
        ({"age_years": 151}, ("age_years", "out_of_range")),
        ({"condition_note": ""}, ("condition_note", "required")),
        ({"condition_note": "x" * 301}, ("condition_note", "too_long")),
    ],
)
def test_an_item_outside_the_limits_names_the_value(
    change: dict[str, Any], problem: tuple[str, str]
) -> None:
    """Whatever else it goes through, no such item can exist."""
    with pytest.raises(InvalidDamagedItemError) as caught:
        replace(damaged_item(), **change)

    assert _problems(caught.value) == [problem]
    assert "xxx" not in str(caught.value), "what somebody typed stays out of logs"


@pytest.mark.parametrize(
    ("cost", "age", "text"),
    [(1, 0, " a\n"), (1_000_000_000, 150, "\N{SMILING FACE WITH OPEN MOUTH}" * 300)],
)
def test_an_item_at_the_limits_is_kept_as_typed(cost: int, age: int, text: str) -> None:
    """Nothing is trimmed or rounded, so what comes back is what was sent."""
    item = replace(
        damaged_item(),
        replacement_cost_cents=cost,
        age_years=age,
        description=text,
        condition_note=text,
    )

    assert (item.replacement_cost_cents, item.age_years) == (cost, age)
    assert (item.description, item.condition_note) == (text, text)


def test_every_fact_may_stay_blank_and_unknown_is_the_blank_answer() -> None:
    """A blank limit isn't "no coverage", so it is never a number."""
    assert (
        SettlementFacts(
            full_replacement_cost_cents=None,
            below_floor_limits=BelowFloorLimits.UNKNOWN,
            coverage_a_limit_cents=None,
            coverage_a_deductible_cents=None,
            coverage_b_limit_cents=None,
            coverage_b_deductible_cents=None,
            building_type=None,
            occupancy=None,
        )
        == BLANK_FACTS
    )


@pytest.mark.parametrize(
    ("fact", "smallest"),
    [
        ("full_replacement_cost_cents", 1),
        ("coverage_a_limit_cents", 0),
        ("coverage_a_deductible_cents", 0),
        ("coverage_b_limit_cents", 0),
        ("coverage_b_deductible_cents", 0),
    ],
)
def test_an_amount_among_the_facts_has_limits_too(fact: str, smallest: int) -> None:
    """A house costs something; a limit or deductible of $0 can be stated."""
    for allowed in (smallest, MAX_AMOUNT_CENTS):
        assert getattr(replace(BLANK_FACTS, **{fact: allowed}), fact) == allowed
    for refused in (smallest - 1, MAX_AMOUNT_CENTS + 1):
        with pytest.raises(InvalidSettlementFactsError) as caught:
            replace(BLANK_FACTS, **{fact: refused})
        assert _problems(caught.value) == [(f"facts/{fact}", "out_of_range")]
        assert "1 " in str(caught.value)


@pytest.mark.parametrize(
    ("key", "choices"),
    [(FieldKey.BUILDING_TYPE, BuildingType), (FieldKey.OCCUPANCY, Occupancy)],
)
def test_a_fact_has_the_same_choices_as_the_review(
    key: FieldKey, choices: type[BuildingType | Occupancy]
) -> None:
    """Either can supply it, so both must speak the same codes."""
    (definition,) = [field for field in FIELD_DEFINITIONS if field.key is key]

    assert {choice.value for choice in choices} == {
        choice.code for choice in definition.choices
    }


def _reviewed(key: FieldKey, value: str | None) -> ReviewedField:
    return ReviewedField(
        key=key, decision=Decision.ACCEPT, value=value, origin=ValueOrigin.EXTRACTION
    )


@pytest.mark.parametrize(
    ("key", "fact", "value"),
    [
        (FieldKey.COVERAGE_A_AMOUNT_OF_COVERAGE, "coverage_a_limit_cents", 5),
        (FieldKey.COVERAGE_A_DEDUCTIBLE, "coverage_a_deductible_cents", 5),
        (FieldKey.COVERAGE_B_AMOUNT_OF_COVERAGE, "coverage_b_limit_cents", 5),
        (FieldKey.COVERAGE_B_DEDUCTIBLE, "coverage_b_deductible_cents", 5),
        (FieldKey.BUILDING_TYPE, "building_type", BuildingType.CONDOMINIUM),
        (FieldKey.OCCUPANCY, "occupancy", Occupancy.TENANT_OCCUPIED),
    ],
)
def test_a_fact_only_fills_what_the_review_left_blank(
    key: FieldKey, fact: str, value: object
) -> None:
    """Two answers to one question would leave open which one counts."""
    facts = replace(BLANK_FACTS, **{fact: value})

    refuse_reviewed_facts(facts, [_reviewed(key, None)])
    refuse_reviewed_facts(BLANK_FACTS, [_reviewed(key, "0.00")])
    with pytest.raises(InvalidSettlementFactsError) as caught:
        refuse_reviewed_facts(facts, [_reviewed(key, "0.00")])

    assert _problems(caught.value) == [(f"facts/{fact}", "already_reviewed")]


def test_a_sheet_holds_thirty_items_and_each_id_once() -> None:
    """A recommendation judges them all in one run, and answers by id."""
    items = tuple(damaged_item() for _ in range(31))
    twin = damaged_item(item_id=items[0].id, location=ItemLocation.BASEMENT)

    SheetContents(items=items[:30], facts=BLANK_FACTS)
    with pytest.raises(InvalidSettlementSheetError) as too_many:
        SheetContents(items=items, facts=BLANK_FACTS)
    with pytest.raises(InvalidSettlementSheetError) as repeated:
        SheetContents(items=(items[0], items[1], twin), facts=BLANK_FACTS)

    assert _problems(too_many.value) == [("items", "too_long")]
    assert _problems(repeated.value) == [("items/2/id", "duplicate")]
    assert "1 " in str(repeated.value)


class TestReplacing:
    """Whose version counts when two tabs hold one sheet."""

    first = SheetContents(items=(damaged_item(),), facts=BLANK_FACTS)
    second = SheetContents(
        items=(), facts=replace(BLANK_FACTS, occupancy=Occupancy.OWNER_UNOCCUPIED)
    )

    def test_a_change_based_on_the_newest_revision_makes_the_next_one(self) -> None:
        """A sheet nobody has saved yet is revision 0."""
        claim_id = ClaimId(uuid.uuid7())

        saved = SettlementSheet.unsaved().replaced(
            claim_id, self.first, seen_revision=0, at=NOON
        )

        assert (saved.revision, saved.contents, saved.changed_at) == (
            1,
            self.first,
            NOON,
        )

    def test_a_change_based_on_an_older_revision_is_refused(self) -> None:
        """It would silently undo what the other tab saved."""
        claim_id = ClaimId(uuid.uuid7())
        saved = SettlementSheet(revision=4, contents=self.first, changed_at=NOON)

        for seen in (3, 5):
            with pytest.raises(StaleSheetError, match=str(claim_id)):
                saved.replaced(claim_id, self.second, seen_revision=seen, at=NOON)

    def test_what_is_stored_already_is_no_change(self) -> None:
        """A retry after a lost answer carries the revision before its own."""
        saved = SettlementSheet(revision=4, contents=self.first, changed_at=NOON)

        again = saved.replaced(
            ClaimId(uuid.uuid7()), self.first, seen_revision=3, at=NOON
        )

        assert again is saved
