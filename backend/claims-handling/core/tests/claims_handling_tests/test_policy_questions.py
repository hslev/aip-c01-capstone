"""The Golden Set's Policy questions against the Policy that a search can find.

The questions are read as plain data, since no context may import `evals`.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from claims_handling.adapters.policy import PackedPolicyText, policy_clauses
from claims_handling.application.ports import UnknownClauseError
from claims_handling.domain import passages_of

SETTLEMENT = Path(__file__).parents[4] / "tooling" / "evals" / "golden" / "settlement"
MANIFEST: dict[str, Any] = json.loads((SETTLEMENT / "manifest.json").read_bytes())
QUESTIONS: list[dict[str, Any]] = json.loads(
    (SETTLEMENT / MANIFEST["policy_questions"]).read_bytes()
)["questions"]
# As many as #173 asks for.
TWO_PLACE_QUESTIONS = 5


def test_the_questions_are_for_the_packed_edition() -> None:
    """A new edition may have moved every clause."""
    assert MANIFEST["policy_edition"] == PackedPolicyText().edition


@pytest.mark.parametrize("question", QUESTIONS, ids=lambda question: question["id"])
def test_a_search_can_find_every_clause_a_question_needs(
    question: dict[str, Any],
) -> None:
    """A mistyped id, or one that searches leave out, could never be found."""
    searchable = {
        clause_id
        for passage in passages_of(policy_clauses())
        if passage.searchable
        for clause_id in passage.clause_ids
    }
    required = question["clauses"]["required"]
    assert required
    assert all(required)
    for clause_id in (each for alternatives in required for each in alternatives):
        try:
            PackedPolicyText().clause(clause_id)
        except UnknownClauseError:
            pytest.fail(f"{question['id']}: the Policy has no clause {clause_id}")
        assert clause_id in searchable, (
            f"{question['id']}: searches leave {clause_id} out"
        )


def test_some_questions_need_clauses_from_two_places() -> None:
    """One passage can't answer them, so they show whether a search finds both."""
    passages = passages_of(policy_clauses())
    from_two_places = [
        question["id"]
        for question in QUESTIONS
        if not any(
            all(
                set(alternatives) & set(passage.clause_ids)
                for alternatives in question["clauses"]["required"]
            )
            for passage in passages
        )
    ]
    assert len(from_two_places) == TWO_PLACE_QUESTIONS
