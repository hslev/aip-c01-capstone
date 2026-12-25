"""What a document says becomes a value the system can compare, or stays blank."""

import math
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from claims_handling.domain import (
    FIELD_DEFINITIONS,
    Box,
    ExtractedField,
    FieldDefinition,
    FieldKey,
    FieldKind,
    InvalidBoxError,
    InvalidConfidenceError,
    Reading,
    normalise,
    read_fields,
)


def _read(key: str, raw: str) -> ExtractedField:
    fields = read_fields({FieldKey(key): Reading(raw=raw, confidence=Decimal(1))})
    return next(field for field in fields if field.key == key)


@pytest.mark.parametrize(
    ("key", "raw", "normalised"),
    [
        ("policy_number", "fl 1234-5678", "FL12345678"),
        ("policyholder_name", "  Marisol\n Vance ", "Marisol Vance"),
        ("property_state", "fl", "FL"),
        ("property_zip", "33901-1234", "33901"),
        ("phone", "(239) 555-0142", "2395550142"),
        ("phone", "+1 239.555.0142", "2395550142"),
        ("email", "M.Vance@Example.com", "m.vance@example.com"),
        ("date_of_loss", "09/28/2026", "2026-09-28"),
        ("date_signed", "2/9/2026", "2026-02-09"),
        ("coverage_a.amount_of_coverage", "$250,000.00", "250000.00"),
        ("coverage_b.deductible", "1250", "1250.00"),
        ("net_amount_claimed", "$ 48,310.55", "48310.55"),
        ("signature_present", "True", "true"),
        (
            "cause_of_loss",
            "(2) Overflow of inland or tidal waters",
            "overflow_of_waters",
        ),
        ("building_type", "Residential 2\u20134 family building", "two_to_four_family"),
        ("building_type", "Non-residential building (business)", "non_residential"),
        ("occupancy", "OWNER-OCCUPIED (principal residence)", "principal_residence"),
    ],
)
def test_what_the_form_says_has_one_canonical_text(
    key: str, raw: str, normalised: str
) -> None:
    """Review, Likely Duplicate and the evals compare values, not spellings."""
    field = _read(key, raw)

    assert (field.raw, field.normalised) == (raw, normalised)


@pytest.mark.parametrize(
    ("key", "raw"),
    [
        ("policy_number", "12345678"),
        ("property_state", "Florida"),
        ("property_zip", "3390"),
        ("phone", "555-0142"),
        ("email", "none"),
        ("date_of_loss", "02/30/2026"),
        ("date_of_loss", "09/28/26"),
        ("date_of_loss", "last Tuesday"),
        ("coverage_a.deductible", "1,25"),
        ("coverage_a.deductible", "-$5.00"),
        ("coverage_a.deductible", "\u0661\u0662"),
        ("signature_present", "maybe"),
        ("cause_of_loss", "rain"),
    ],
)
def test_text_that_cannot_be_read_stays_blank_with_its_words(
    key: str, raw: str
) -> None:
    """A guess would look like something the document says."""
    field = _read(key, raw)

    assert (field.raw, field.normalised) == (raw, None)


def test_every_field_is_there_whatever_was_found() -> None:
    """The Adjuster has to see what is missing, so a missing field has a row too."""
    box = Box(page=1, left=0.1, top=0.2, width=0.3, height=0.01)
    found = Reading(raw="Marisol Vance", confidence=Decimal("0.98765"), boxes=(box,))
    empty = Reading(raw=" ", confidence=Decimal("0.1"), boxes=(box,))

    fields = read_fields(
        {FieldKey.POLICYHOLDER_NAME: found, FieldKey.PROPERTY_CITY: empty}
    )

    assert [field.key for field in fields] == [d.key for d in FIELD_DEFINITIONS]
    assert {field.key for field in fields} == set(FieldKey)
    by_key = {field.key: field for field in fields}
    name = by_key[FieldKey.POLICYHOLDER_NAME]
    assert (name.confidence, name.boxes) == (Decimal("0.988"), (box,))
    city, phone = by_key[FieldKey.PROPERTY_CITY], by_key[FieldKey.PHONE]
    assert (city.raw, city.normalised, city.boxes) == (None, None, ())
    assert (phone.raw, phone.normalised, phone.confidence) == (None, None, None)


@given(raw=st.text(max_size=60), key=st.sampled_from(FieldKey))
def test_no_text_makes_reading_a_field_fail(raw: str, key: FieldKey) -> None:
    """Documents are attacker-controlled; one odd value must not lose the other 20."""
    assert _read(key, raw).key is key


@given(cents=st.integers(0, 10**12 - 1))
def test_an_amount_keeps_every_cent(cents: int) -> None:
    """Amounts are paid out, so none may pass through a float."""
    dollars = Decimal(cents) / 100

    assert (
        _read("net_amount_claimed", f"${dollars:,.2f}").normalised == f"{dollars:.2f}"
    )


@pytest.mark.parametrize("definition", FIELD_DEFINITIONS, ids=lambda d: d.key)
def test_canonical_text_reads_as_itself(definition: FieldDefinition) -> None:
    """An Adjuster corrects what the screen shows, which is canonical already."""
    canonical = {
        FieldKind.TEXT: ["Marisol Vance"],
        FieldKind.POLICY_NUMBER: ["FL12345678"],
        FieldKind.REGION: ["FL"],
        FieldKind.ZIP: ["33901"],
        FieldKind.PHONE: ["2395550142"],
        FieldKind.EMAIL: ["m.vance@example.com"],
        FieldKind.DATE: ["2026-09-28"],
        FieldKind.CHOICE: [choice.code for choice in definition.choices],
        FieldKind.MONEY: ["48310.55"],
        FieldKind.YES_NO: ["true", "false"],
    }[definition.kind]

    assert [normalise(definition, text) for text in canonical] == canonical


def test_an_iso_date_that_does_not_exist_stays_unread() -> None:
    """The same rule as for a date as the form writes it."""
    assert _read("date_of_loss", "2026-02-30").normalised is None


@pytest.mark.parametrize(
    "off",
    [{"page": 0}, {"left": -0.1}, {"top": 1.1}, {"width": 87.0}, {"height": math.nan}],
)
def test_a_box_lies_on_a_page(off: dict[str, Any]) -> None:
    """The page's highlight is drawn from it, in fractions and never in pixels."""
    place: dict[str, Any] = {
        "page": 1,
        "left": 0.1,
        "top": 0.2,
        "width": 0.3,
        "height": 0.01,
    }

    with pytest.raises(InvalidBoxError, match="not on a page"):
        Box(**(place | off))


@pytest.mark.parametrize("confidence", ["-0.1", "1.01", "93", "NaN"])
def test_a_confidence_is_between_none_and_all(confidence: str) -> None:
    """A percentage would pass for a very sure field, and nobody would look at it."""
    with pytest.raises(InvalidConfidenceError, match="between 0 and 1"):
        Reading(raw="x", confidence=Decimal(confidence))
