"""Extracted Field: one value read from a Proof of Loss, and its canonical text."""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Self, override

from claims_handling.domain.errors import InvalidInput
from claims_handling.domain.field_definition import (
    FIELD_DEFINITIONS,
    FieldDefinition,
    FieldKind,
)
from claims_handling.domain.policy_number import PolicyNumber
from claims_handling.domain.region import Region

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from claims_handling.domain.field_definition import Choice, FieldKey

_ISO_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_DATE = re.compile(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})")
_MONEY = re.compile(r"\$?\s*((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,12})(?:\.[0-9]{2})?)")
_ZIP = re.compile(r"([0-9]{5})(?:-?[0-9]{4})?")
_PHONE = re.compile(r"(?:\+?1)?([0-9]{10})")
_PHONE_SEPARATORS = re.compile(r"[\s().-]+")
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_OPTION_NUMBER = re.compile(r"^\s*\([0-9]\)")
_NOT_WORD = re.compile(r"[^a-z0-9]+")
_THREE_PLACES = Decimal("0.001")


@dataclass(kw_only=True)
class InvalidBoxError(InvalidInput):
    """A place that no page has."""

    @override
    def __str__(self) -> str:
        return "the box is not on a page"


@dataclass(kw_only=True)
class InvalidConfidenceError(InvalidInput):
    """A confidence on another scale."""

    @override
    def __str__(self) -> str:
        return "a confidence is between 0 and 1"


@dataclass(frozen=True, slots=True, kw_only=True)
class Box:
    """Where on the document a value was found, in fractions of the page (0 to 1)."""

    # From 1, as a reader counts pages.
    page: int
    left: float
    top: float
    width: float
    height: float

    def __post_init__(self) -> None:
        """Reject pixels, percentages and page 0."""
        sides = (self.left, self.top, self.width, self.height)
        if self.page < 1 or not all(0 <= side <= 1 for side in sides):
            raise InvalidBoxError


@dataclass(frozen=True, slots=True, kw_only=True)
class Reading:
    """What the reader of a document says about one field, before anyone checks it."""

    raw: str
    confidence: Decimal | None
    boxes: tuple[Box, ...] = ()

    def __post_init__(self) -> None:
        """Reject a confidence that isn't a fraction."""
        if self.confidence is None:
            return
        if not self.confidence.is_finite() or not 0 <= self.confidence <= 1:
            raise InvalidConfidenceError


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtractedField:
    """One field of one Proof of Loss.

    ``raw`` is None when the document doesn't have it. ``normalised`` is None too
    when the text can't be read as what the field holds: the Adjuster sees the text
    and decides, because a guess would look like a value somebody read.
    """

    key: FieldKey
    raw: str | None
    normalised: str | None
    # Ranks fields for review; it is no probability.
    confidence: Decimal | None
    boxes: tuple[Box, ...]

    @classmethod
    def read(cls, definition: FieldDefinition, reading: Reading | None) -> Self:
        """Take a reading as it is and add the canonical text, if it has one."""
        if reading is None or not reading.raw.strip():
            reading = Reading(
                raw="", confidence=None if reading is None else reading.confidence
            )
        return cls(
            key=definition.key,
            raw=reading.raw or None,
            normalised=normalise(definition, reading.raw) if reading.raw else None,
            confidence=None
            if reading.confidence is None
            else reading.confidence.quantize(_THREE_PLACES),
            boxes=reading.boxes,
        )


def read_fields(readings: Mapping[FieldKey, Reading]) -> tuple[ExtractedField, ...]:
    """Every field of the definition, blank where there is no reading."""
    return tuple(
        ExtractedField.read(definition, readings.get(definition.key))
        for definition in FIELD_DEFINITIONS
    )


def normalise(definition: FieldDefinition, raw: str) -> str | None:
    """The canonical text of what a field says, or None when it can't be read so.

    An ISO date, dollars with two decimals, the code of a choice, true or false.
    Canonical text reads as itself, so a correction goes the same way.
    """
    text = " ".join(raw.split())
    if definition.kind is FieldKind.CHOICE:
        return _choice(definition.choices, text)
    try:
        return _NORMALISERS[definition.kind](text)
    except InvalidInput:
        return None


def _choice(choices: tuple[Choice, ...], text: str) -> str | None:
    wanted = _words(_OPTION_NUMBER.sub("", text))
    return next(
        (c.code for c in choices if text == c.code or _words(c.printed) == wanted), None
    )


def _words(text: str) -> str:
    # Readers differ on dashes, quotes and spacing, never on the words.
    return _NOT_WORD.sub(" ", text.lower()).strip()


def _date(text: str) -> str | None:
    if match := _DATE.fullmatch(text):
        month, day, year = map(int, match.groups())
    elif match := _ISO_DATE.fullmatch(text):
        year, month, day = map(int, match.groups())
    else:
        return None
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _money(text: str) -> str | None:
    if (match := _MONEY.fullmatch(text)) is None:
        return None
    return f"{Decimal(match[1].replace(',', '')):.2f}"


def _zip(text: str) -> str | None:
    match = _ZIP.fullmatch(text)
    return None if match is None else str(match[1])


def _phone(text: str) -> str | None:
    match = _PHONE.fullmatch(_PHONE_SEPARATORS.sub("", text))
    return None if match is None else str(match[1])


def _email(text: str) -> str | None:
    return text.lower() if _EMAIL.fullmatch(text) else None


def _yes_no(text: str) -> str | None:
    return text.lower() if text.lower() in {"true", "false"} else None


_NORMALISERS: Mapping[FieldKind, Callable[[str], str | None]] = {
    FieldKind.TEXT: str,
    FieldKind.POLICY_NUMBER: lambda text: PolicyNumber.parse(text).value,
    FieldKind.REGION: lambda text: Region.parse(text).code,
    FieldKind.ZIP: _zip,
    FieldKind.PHONE: _phone,
    FieldKind.EMAIL: _email,
    FieldKind.DATE: _date,
    FieldKind.MONEY: _money,
    FieldKind.YES_NO: _yes_no,
}
