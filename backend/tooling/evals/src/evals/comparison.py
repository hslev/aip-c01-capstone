"""One field against its Source Record: exactly equal once normalised, or not."""

from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from contracts.claims_handling.api import ClaimField, FieldKey
    from evals.golden_set import SourceField

_FREE_TEXT = frozenset({"policyholder_name", "property_street", "property_city"})
_AMOUNTS = frozenset(
    {
        "coverage_a.amount_of_coverage",
        "coverage_a.deductible",
        "coverage_a.amount_claimed",
        "coverage_b.amount_of_coverage",
        "coverage_b.deductible",
        "coverage_b.amount_claimed",
        "net_amount_claimed",
    }
)


class Outcome(StrEnum):
    """What came of reading one field."""

    CORRECT = "correct"
    WRONG = "wrong"
    MISSED = "missed"
    # Something was read where there is nothing, or nothing that can be parsed.
    SPURIOUS = "spurious"
    CORRECT_BLANK = "correct-blank"

    @property
    def is_right(self) -> bool:
        """Whether it counts toward accuracy."""
        return self in {Outcome.CORRECT, Outcome.CORRECT_BLANK}


def compare(key: FieldKey, truth: SourceField, read: ClaimField | None) -> Outcome:
    """Judge what was read; None when the answer doesn't have the field."""
    value = None if read is None else read.normalised
    if truth.value is not None:
        if value is None:
            return Outcome.MISSED
        return Outcome.CORRECT if is_same(key, truth.value, value) else Outcome.WRONG
    if value is not None:
        return Outcome.SPURIOUS
    # The Adjuster has to see the words nobody can parse.
    if truth.printed is not None and (read is None or read.raw is None):
        return Outcome.MISSED
    return Outcome.CORRECT_BLANK


def is_same(key: FieldKey, true_value: str, value: str) -> bool:
    """Equal, but for the case and spacing of free text and how cents are written."""
    if key in _FREE_TEXT:
        return _plain(true_value) == _plain(value)
    if key in _AMOUNTS:
        return _cents(true_value) == _cents(value)
    return true_value == value


def _plain(text: str) -> str:
    return " ".join(text.casefold().split())


def _cents(amount: str) -> int:
    return int(Decimal(amount) * 100)
