"""Redacted Copy: a Proof of Loss's text with every personal detail masked."""

import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from claims_handling.domain.errors import InvalidInput
from claims_handling.domain.field_definition import FieldKey
from claims_handling.domain.policy_number import find_policy_numbers

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from claims_handling.domain.extracted_field import Reading

_POLICY_NUMBER = "POLICY_NUMBER"
# The fields that are personal details, under the names the detector has for them.
_PERSONAL = {
    FieldKey.POLICY_NUMBER: _POLICY_NUMBER,
    FieldKey.POLICYHOLDER_NAME: "NAME",
    FieldKey.PROPERTY_STREET: "ADDRESS",
    FieldKey.PROPERTY_CITY: "ADDRESS",
    FieldKey.PROPERTY_STATE: "ADDRESS",
    FieldKey.PROPERTY_ZIP: "ADDRESS",
    FieldKey.PHONE: "PHONE",
    FieldKey.EMAIL: "EMAIL",
}
_WORD = re.compile(r"[^\W_]+")
# As long as a state's code: "IN" is one, "in" is a word.
_CODE = 2
# A date alone points at nobody, and the text is of little use without the loss's.
_KEPT = frozenset({"DATE_TIME"})


@dataclass(kw_only=True)
class InvalidPiiSpanError(InvalidInput):
    """No characters lie between the two ends."""

    start: int
    end: int

    @override
    def __str__(self) -> str:
        return f"{self.start} to {self.end} isn't a part of a text"


@dataclass(frozen=True, slots=True, kw_only=True)
class PiiSpan:
    """A personal detail in a text: what kind, and from where up to where."""

    # As whoever found it calls it, such as NAME.
    kind: str
    start: int
    end: int

    def __post_init__(self) -> None:
        """Reject an empty one, and one that would count from the text's end."""
        if not 0 <= self.start < self.end:
            raise InvalidPiiSpanError(start=self.start, end=self.end)


@dataclass(frozen=True, slots=True, kw_only=True)
class RedactedText:
    """A text without its personal details, and how many of each kind it had."""

    text: str
    counts: Mapping[str, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Redaction:
    """Where a Redacted Copy is, and what was masked in it: numbers, no values."""

    key: str
    counts: Mapping[str, int]


def find_read_values(
    text: str, readings: Mapping[FieldKey, Reading]
) -> tuple[PiiSpan, ...]:
    """Where the values that were read as personal fields stand in ``text``.

    Every place counts, whatever is between a value's words there: a scan's text
    breaks lines and loses marks. A single character isn't looked for, as it would
    also be a box's tick.
    """
    return tuple(
        PiiSpan(kind=kind, start=start, end=end)
        for key, kind in _PERSONAL.items()
        if key in readings
        for start, end in _places(text, readings[key].raw)
    )


def _places(text: str, value: str) -> Iterator[tuple[int, int]]:
    words = _WORD.findall(value)
    length = sum(map(len, words))
    if length < _CODE:
        return
    pattern = rf"(?<![^\W_]){r'[\W_]*'.join(words)}(?![^\W_])"
    flags = re.NOFLAG if length == _CODE else re.IGNORECASE
    for match in re.finditer(pattern, text, flags):
        yield match.span()


def mask_pii(text: str, found: Iterable[PiiSpan]) -> RedactedText:
    """Put ``[KIND]`` where each detail stood, policy numbers included.

    Those are found here; everything else is ``found``. Dates stay. Details that
    overlap are masked as one, under the name of the longest.
    """
    policy_numbers = (
        PiiSpan(kind=_POLICY_NUMBER, start=start, end=end)
        for start, end in find_policy_numbers(text)
    )
    spans = [*(span for span in found if span.kind not in _KEPT), *policy_numbers]
    parts: list[str] = []
    counts: Counter[str] = Counter()
    done = 0
    for span in _merged(spans):
        parts += [text[done : span.start], f"[{span.kind}]"]
        counts[span.kind] += 1
        done = span.end
    return RedactedText(text="".join([*parts, text[done:]]), counts=dict(counts))


def _merged(spans: Iterable[PiiSpan]) -> list[PiiSpan]:
    groups: list[list[PiiSpan]] = []
    end = 0
    for span in sorted(spans, key=lambda span: (span.start, span.end)):
        if groups and span.start < end:
            groups[-1].append(span)
            end = max(end, span.end)
        else:
            groups.append([span])
            end = span.end
    return [
        PiiSpan(
            kind=max(group, key=lambda span: span.end - span.start).kind,
            start=group[0].start,
            end=max(span.end for span in group),
        )
        for group in groups
    ]
