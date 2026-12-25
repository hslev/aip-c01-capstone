"""Which personal details a Redacted Copy still shows."""

from typing import TYPE_CHECKING

import pytest

from evals.golden_set import SourceField
from evals.pii import Leaks, find_leaks

if TYPE_CHECKING:
    from contracts.claims_handling.api import FieldKey

_FIELDS: dict[FieldKey, SourceField] = {
    "policyholder_name": SourceField(
        value="Marisol Vance", printed="Marisol Vance", pii="NAME"
    ),
    "phone": SourceField(value="2395550142", printed="(239) 555-0142", pii="PHONE"),
    "policy_number": SourceField(
        value="FL12345678", printed="FL12345678", pii="NFIP_POLICY_NUMBER"
    ),
    "property_state": SourceField(value="OR", printed="OR", pii="ADDRESS"),
    "date_of_loss": SourceField(value="2026-04-30", printed="04/30/2026", pii=None),
}
_CLEAN = "FLOOD insurance [NAME] of [ADDRESS], date of loss 04/30/2026, this or that"


def test_a_redacted_copy_without_any_labelled_value_is_clean() -> None:
    """What isn't personal stays, and a state's letters are in other words too."""
    assert find_leaks(_CLEAN, _FIELDS) == Leaks(exact=(), near=())


@pytest.mark.parametrize(
    ("left", "field"),
    [
        ("MARISOL\n  VANCE", "policyholder_name"),
        ("(239) 555-0142", "phone"),
        ("2395550142", "phone"),
        ("239-555-0142", "phone"),
        ("FL12345678", "policy_number"),
        ("FL 1234 5678", "policy_number"),
        ("Portland, OR 97201", "property_state"),
    ],
)
def test_a_value_that_is_still_readable_is_an_exact_leak(
    left: str, field: FieldKey
) -> None:
    """However it is broken or written."""
    assert find_leaks(f"{_CLEAN} {left}", _FIELDS) == Leaks(exact=(field,), near=())


@pytest.mark.parametrize("left", ["Marisol Vanse", "Mariso Vance", "Mariisol Vance"])
def test_a_value_with_one_misread_letter_a_word_is_a_near_leak(left: str) -> None:
    """A person can still read it, but it may be a coincidence."""
    assert find_leaks(f"{_CLEAN} {left}", _FIELDS) == Leaks(
        exact=(), near=("policyholder_name",)
    )


@pytest.mark.parametrize("left", ["Marisol", "Marosal Vance", "12395550142"])
def test_part_of_a_value_or_another_value_is_no_leak(left: str) -> None:
    """Two letters off is another name."""
    assert find_leaks(f"{_CLEAN} {left}", _FIELDS) == Leaks(exact=(), near=())
