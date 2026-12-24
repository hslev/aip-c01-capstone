"""What counts as a right reading of one field."""

from typing import TYPE_CHECKING

import pytest

from contracts.claims_handling.api import ClaimField
from evals.comparison import Outcome, compare
from evals.golden_set import SourceField

if TYPE_CHECKING:
    from contracts.claims_handling.api import FieldKey


def _read(key: FieldKey, normalised: str | None, *, raw: str | None) -> ClaimField:
    return ClaimField(
        field=key,
        origin="extraction",
        raw=raw,
        normalised=normalised,
        confidence=0.9,
        boxes=[],
    )


@pytest.mark.parametrize(
    ("key", "truth", "read", "outcome"),
    [
        ("policy_number", "FL12345678", "FL12345678", Outcome.CORRECT),
        ("policy_number", "FL12345678", "fl12345678", Outcome.WRONG),
        ("policyholder_name", "Marisol Vance", "MARISOL  VANCE", Outcome.CORRECT),
        ("policyholder_name", "Marisol Vance", "Marisol Vence", Outcome.WRONG),
        ("net_amount_claimed", "60790.50", "60790.5", Outcome.CORRECT),
        ("net_amount_claimed", "60790.50", "60790.51", Outcome.WRONG),
        ("date_of_loss", "2026-04-30", "2026-04-29", Outcome.WRONG),
        ("date_of_loss", "2026-04-30", None, Outcome.MISSED),
        ("date_of_loss", None, "2026-04-30", Outcome.SPURIOUS),
        ("date_of_loss", None, None, Outcome.CORRECT_BLANK),
    ],
)
def test_a_field_is_right_only_when_it_equals_the_truth(
    key: FieldKey, truth: str | None, read: str | None, outcome: Outcome
) -> None:
    """One cent or one day off is as wrong as any other value."""
    field = SourceField(value=truth, printed=truth, pii=None)

    assert compare(key, field, _read(key, read, raw=read)) is outcome


@pytest.mark.parametrize(
    ("raw", "normalised", "outcome"),
    [
        ("September 28th", None, Outcome.CORRECT_BLANK),
        (None, None, Outcome.MISSED),
        ("September 28th", "2025-09-28", Outcome.SPURIOUS),
    ],
)
def test_words_nobody_can_parse_must_reach_the_adjuster_as_they_are(
    raw: str | None, normalised: str | None, outcome: Outcome
) -> None:
    """A blank without them hides that the document says something."""
    truth = SourceField(value=None, printed="September 28th", pii=None)
    read = _read("date_of_loss", normalised, raw=raw)

    assert compare("date_of_loss", truth, read) is outcome


def test_a_field_the_answer_leaves_out_was_missed() -> None:
    """A failed extraction answers with no fields at all."""
    truth = SourceField(value="FL", printed="FL", pii="ADDRESS")

    assert compare("property_state", truth, None) is Outcome.MISSED
