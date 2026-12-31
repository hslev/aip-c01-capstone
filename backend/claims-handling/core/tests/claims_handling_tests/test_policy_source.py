"""Reading the Policy's clauses out of the eCFR XML."""

import hashlib
from pathlib import Path

import pytest

from claims_handling.adapters.policy import policy_clauses
from claims_handling.adapters.policy.ecfr import UnreadablePolicyError, read_clauses

_SOURCE = (
    Path(__file__).resolve().parents[2]
    / "policy/sfip-dwelling-form-ecfr-2026-12-23.xml"
)
# Of the file as it was downloaded, recorded by the research in #149.
_SHA256 = "76d2bd2ef72c2221b4d17dd23b4eaa3eb6531345dfa279c4d54db41cf0c837e0"
# Counted by that research, with a script of its own.
_CLAUSES = 492


def _appendix(*blocks: str) -> bytes:
    return f"<DIV9><HD1>I. Agreement\n</HD1>{''.join(blocks)}</DIV9>".encode()


def test_the_source_is_what_the_ecfr_published() -> None:
    """A Clause is quoted as the law's own words, so nobody may touch them up."""
    assert hashlib.sha256(_SOURCE.read_bytes()).hexdigest() == _SHA256


def test_every_clause_is_read_once() -> None:
    """A clause that got lost or merged could never be cited."""
    assert len({clause.id for clause in policy_clauses()}) == _CLAUSES
    assert len(policy_clauses()) == _CLAUSES


def test_depth_follows_from_how_a_label_is_written() -> None:
    """The XML nests nothing, and "(i)" is a letter after "(h)", else a numeral."""
    letters = "".join(f"<P>({letter}) x</P>" for letter in "abcdefghi")
    xml = _appendix("<P>A. x</P><P>1. x</P><P>a. x</P><P>(1) x</P>", letters)

    ids = [clause.id for clause in read_clauses(xml, {})]
    assert ids[-1] == "I.A.1.a.1.i"

    numerals = _appendix(
        "<P>1. x</P><P>a. x</P><P>(1) x</P><P>(a) x</P><P>(i) x</P><P>(ii) x</P>"
    )
    ids = [clause.id for clause in read_clauses(numerals, {})]
    assert ids[-2:] == ["I.1.a.1.a.i", "I.1.a.1.a.ii"]


def test_a_paragraph_missing_from_the_hand_checked_list_is_refused() -> None:
    """It may be the exception that turns a loss from excluded to insured."""
    with pytest.raises(UnreadablePolicyError, match="Unless we say otherwise"):
        read_clauses(_appendix("<P>A. x</P><P>Unless we say otherwise.</P>"), {})


def test_a_listed_paragraph_that_is_gone_is_refused() -> None:
    """The list was checked against another text, so all of it is in doubt."""
    with pytest.raises(UnreadablePolicyError, match="Unless we say"):
        read_clauses(_appendix("<P>A. x</P>"), {"Unless we say": "I.A"})


def test_a_paragraph_printed_twice_is_refused() -> None:
    """The same words may apply to a different clause the second time."""
    twice = "<P>Unless we say otherwise.</P>" * 2

    with pytest.raises(UnreadablePolicyError, match="exactly once"):
        read_clauses(_appendix("<P>A. x</P>", twice), {"Unless we say": "I.A"})


@pytest.mark.parametrize(
    ("blocks", "problem"),
    [
        ("<P>A. x</P><P>C. x</P>", "out of order"),
        ("<P>2. x</P>", "out of order"),
        ("<HD2>Definitions\n</HD2>", "without a label"),
        ("<P>A. x</P><TABLE>1</TABLE>", "unknown tag"),
        ("<P>A. x", "not XML"),
    ],
)
def test_a_layout_it_does_not_know_is_refused(blocks: str, problem: str) -> None:
    """A new edition that is misread in silence would give clauses the wrong ids."""
    with pytest.raises(UnreadablePolicyError, match=problem):
        read_clauses(_appendix(blocks), {})


def test_a_paragraph_can_only_belong_to_a_clause_around_it() -> None:
    """A slip in the list must not move words to another part of the Policy."""
    with pytest.raises(UnreadablePolicyError, match=r"not printed within I\.A"):
        read_clauses(
            _appendix("<P>A. x</P><P>B. x</P><P>Unless.</P>"), {"Unless.": "I.A"}
        )
