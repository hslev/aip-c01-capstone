"""Looking up a Clause of the Policy, offline."""

import pytest

from claims_handling.adapters.policy import PackedPolicyText
from claims_handling.application.ports import PolicyText, UnknownClauseError
from claims_handling.domain import NotFound


@pytest.fixture(scope="module")
def policy() -> PolicyText:
    """The Policy as every deployable packs it."""
    return PackedPolicyText()


def test_a_clause_is_found_by_its_printed_path(policy: PolicyText) -> None:
    """An Adjuster reads the Policy's own words, and under which headings they are."""
    clause = policy.clause("III.A.8.a.3")

    assert clause.id == "III.A.8.a.3"
    assert clause.headings == (
        "III. Property Insured",
        "A. Coverage A\N{EM DASH}Building Property",
    )
    assert clause.text == (
        "Drywall for walls and ceilings in a basement and the cost of labor to nail "
        "it, unfinished and unfloated and not taped, to the framing;"
    )


def test_a_clause_that_is_a_heading_has_its_own_heading_last(
    policy: PolicyText,
) -> None:
    """Coverage B is cited as a whole, though the Policy prints only its title."""
    clause = policy.clause("III.B")

    assert clause.headings[-1] == "B. Coverage B\N{EM DASH}Personal Property"
    assert clause.text == ""


@pytest.mark.parametrize(
    "clause_id", ["III.A.99", "iii.a.8", "III.A.8.a.(3)", "III.A.8 ", ""]
)
def test_an_unknown_clause_is_reported_without_repeating_it(
    policy: PolicyText, clause_id: str
) -> None:
    """A model can make up a citation, and its text must not reach the logs."""
    with pytest.raises(UnknownClauseError) as caught:
        policy.clause(clause_id)

    assert isinstance(caught.value, NotFound)
    assert caught.value.clause_id == clause_id
    assert str(caught.value) == "the Policy has no such clause"


def test_the_policy_names_its_edition(policy: PolicyText) -> None:
    """A path is only stable within an edition, so a citation needs both."""
    assert policy.edition == "F-122 / October 2021"


@pytest.mark.parametrize(
    ("clause_id", "words"),
    [
        ("V.D.5", "unless there is a flood in the area"),
        ("V.C", "We do, however, pay for losses from mudflow"),
        ("VI.A", "two times the deductible"),
        ("VII.R.4.a.2", "This proportion is determined as follows"),
        ("VII.B.2", "maximum coverage available under the Act, of $250,000"),
        ("III.B.8", "no more than $2,500 for any one loss"),
    ],
)
def test_a_paragraph_without_a_number_is_part_of_the_clause_it_applies_to(
    policy: PolicyText, clause_id: str, words: str
) -> None:
    """These change the outcome; a citation that left them out would mislead."""
    assert words in policy.clause(clause_id).text


def test_a_paragraph_printed_after_the_subclauses_says_where(
    policy: PolicyText,
) -> None:
    """Whoever shows the whole Policy must print it in the Policy's own order."""
    clause = policy.clause("V.D.5")

    assert clause.opening == "Water or water-borne material that:"
    assert [paragraph.after for paragraph in clause.later] == ["V.D.5.c"]
