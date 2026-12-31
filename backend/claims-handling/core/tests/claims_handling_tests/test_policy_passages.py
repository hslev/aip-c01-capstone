"""Cutting the Policy into the passages that a search returns."""

import re
from typing import TYPE_CHECKING

import pytest

from claims_handling.adapters.policy import policy_clauses
from claims_handling.domain import (
    Clause,
    ClauseId,
    LaterParagraph,
    Passage,
    PolicyTopic,
    UnfiledClauseError,
    passages_of,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

# About 2,000 characters, and what the longest single clause needs beyond that.
_USUAL_SIZE = 2_000
_LARGEST = 3_000
_LINE = re.compile(r"\[([IVX]+(?:\.[A-Za-z0-9]+)*)\] \S.*")


@pytest.fixture(scope="module")
def passages() -> Sequence[Passage]:
    """The passages of the real Policy."""
    return passages_of(policy_clauses())


def _with(passages: Sequence[Passage], clause_id: str) -> Passage:
    """The passage a clause is in for itself, not as another one's lead-in."""
    return min(
        (passage for passage in passages if clause_id in passage.clause_ids),
        key=lambda passage: len(passage.text),
    )


def _clause(clause_id: str, text: str, *later: LaterParagraph) -> Clause:
    return Clause(
        id=ClauseId(clause_id),
        headings=("IV. Property Not Insured",),
        opening=text,
        later=later,
    )


def test_a_passage_is_a_clause_with_everything_under_it(
    passages: Sequence[Passage],
) -> None:
    """The basement list means nothing without its lead-in, nor the other way round."""
    passage = next(p for p in passages if p.id == "III.A.8")

    lines = passage.text.splitlines()
    assert lines[:3] == [
        "[III] Property Insured",
        "[III.A] Coverage A\N{EM DASH}Building Property",
        "[III.A] We insure against direct physical loss by or from flood to:",
    ]
    assert lines[3].startswith("[III.A.8] Items of property below the lowest")
    assert "[III.A.8.a.13] Sump pumps;" in lines
    assert lines[-1] == "[III.A.8.b] Clean-up."


def test_every_line_carries_its_clause_id(passages: Sequence[Passage]) -> None:
    """The agent cites exact clauses from what it reads, not the passage."""
    for passage in passages:
        cited = [_LINE.fullmatch(line) for line in passage.text.splitlines()]
        assert None not in cited, passage.id
        found = dict.fromkeys(match[1] for match in cited if match)
        assert tuple(found) == passage.clause_ids


def test_every_word_of_the_policy_is_in_a_passage(
    passages: Sequence[Passage],
) -> None:
    """A clause left out of the index could never be found."""
    lines = {line for passage in passages for line in passage.text.splitlines()}

    for clause in policy_clauses():
        for paragraph in filter(None, clause.text.split("\n")):
            assert f"[{clause.id}] {paragraph}" in lines


def test_passages_stay_near_the_size_a_search_works_best_with(
    passages: Sequence[Passage],
) -> None:
    """Only one clause that can't be cut, with a long lead-in, may go over."""
    long = {p.id: len(p.text) for p in passages if len(p.text) > _USUAL_SIZE}

    assert list(long) == ["VII.Q.2.b.2"]
    assert max(long.values()) < _LARGEST


def test_passages_have_ids_of_their_own(passages: Sequence[Passage]) -> None:
    """Each becomes one file, so two with one id would overwrite each other."""
    assert len({passage.id for passage in passages}) == len(passages)
    assert all(re.fullmatch(r"[A-Za-z0-9.-]+", passage.id) for passage in passages)


def test_a_long_clause_is_split_and_each_part_repeats_its_lead_in() -> None:
    """A part must still say whether it lists what is insured or what isn't."""
    items = [_clause(f"IV.{n}", f"{n} " + "x" * 700) for n in range(1, 5)]
    exception = LaterParagraph(after=ClauseId("IV.4"), text="Unless it floats.")

    first, second = passages_of([_clause("IV", "We do not insure:", exception), *items])

    assert (first.id, second.id) == ("IV.1-IV.2", "IV.3-IV.4")
    for part in (first, second):
        lines = part.text.splitlines()
        assert lines[:2] == [
            "[IV] Property Not Insured",
            "[IV] We do not insure:",
        ]
        assert lines[-1] == "[IV] Unless it floats."


def test_an_exception_stays_with_the_exclusion_it_limits(
    passages: Sequence[Passage],
) -> None:
    """Without it, every sewer backup in a flood would look excluded."""
    passage = _with(passages, "V.D.5.a")

    assert "[V.D.5] unless there is a flood in the area" in passage.text


@pytest.mark.parametrize(
    ("clause_id", "topic"),
    [
        ("II.C.5", PolicyTopic.DEFINITIONS),
        ("I.A.1", PolicyTopic.BUILDING_COVERAGE),
        ("III.A.7.s", PolicyTopic.BUILDING_COVERAGE),
        ("III.B.8.e", PolicyTopic.CONTENTS_COVERAGE),
        ("III.C.1.a", PolicyTopic.OTHER_COVERAGES),
        ("III.D.2", PolicyTopic.OTHER_COVERAGES),
        ("IV.14", PolicyTopic.NOT_INSURED),
        ("V.D.8", PolicyTopic.EXCLUSIONS),
        ("VI.B", PolicyTopic.DEDUCTIBLES),
        ("VII.R.4.f", PolicyTopic.LOSS_SETTLEMENT),
        ("VII.O", PolicyTopic.GENERAL_TERMS),
        ("X", PolicyTopic.GENERAL_TERMS),
    ],
)
def test_a_passage_has_the_topic_of_its_clauses(
    passages: Sequence[Passage], clause_id: str, topic: PolicyTopic
) -> None:
    """The agent can narrow a search to one topic, which must hold what it says."""
    assert _with(passages, clause_id).topic is topic


@pytest.mark.parametrize(
    "clause_id",
    [
        "I.F",  # one policy pays for a building
        "I.G",  # $250,000 for a unit under two policies
        "VII.A.1",  # pairs and sets
        "VII.B.2",  # other insurance
        "VII.D.3.a.2",  # a claim settled on reduced coverage
        "VII.F",  # a hazard you increased
        "VII.H.3.b",  # damaged property taken over at its value
        "VII.L",  # salvage taken off the payment
        "VII.M",  # an appraisal sets the amount
        "VII.Q.1",  # continuous lake flooding
        "VIII.A.1.a",  # void for fraud
        "VIII.B.1.b",  # void for other reasons
        "VIII.D.3.a",  # payment under one policy only
    ],
)
def test_what_decides_coverage_or_an_amount_can_be_searched(
    passages: Sequence[Passage], clause_id: str
) -> None:
    """These stand among general conditions, which every search leaves out."""
    assert _with(passages, clause_id).searchable


def test_only_other_coverages_and_general_terms_are_left_out_of_a_search(
    passages: Sequence[Passage],
) -> None:
    """They are indexed for completeness, but no Damaged Item is judged by them."""
    assert {p.topic for p in passages} == set(PolicyTopic)
    assert {p.topic for p in passages if not p.searchable} == {
        PolicyTopic.OTHER_COVERAGES,
        PolicyTopic.GENERAL_TERMS,
    }


def test_a_clause_without_a_topic_is_refused() -> None:
    """An article new in the next edition has to be filed by a person first."""
    with pytest.raises(UnfiledClauseError, match="XI"):
        passages_of([_clause("XI.A", "x")])
