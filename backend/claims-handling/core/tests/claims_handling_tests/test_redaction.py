"""Masking a Proof of Loss's text: what goes, what stays, and what is counted."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from claims_handling.domain import (
    FieldKey,
    InvalidPiiSpanError,
    PiiSpan,
    Reading,
    RedactedText,
    find_read_values,
    mask_pii,
)


def _span(text: str, value: str, kind: str) -> PiiSpan:
    start = text.index(value)
    return PiiSpan(kind=kind, start=start, end=start + len(value))


def test_every_found_value_gives_way_to_its_kind_and_is_counted() -> None:
    """The reader still sees what stood there; the counts are all that is stored."""
    text = "Leslie Guerrero, 66156 Mullins Land. Agent: Sam Ott."

    redacted = mask_pii(
        text,
        [
            _span(text, "Sam Ott", "NAME"),
            _span(text, "Leslie Guerrero", "NAME"),
            _span(text, "66156 Mullins Land", "ADDRESS"),
        ],
    )

    assert redacted == RedactedText(
        text="[NAME], [ADDRESS]. Agent: [NAME].", counts={"NAME": 2, "ADDRESS": 1}
    )


def test_a_date_stays_unless_it_is_part_of_something_else() -> None:
    """The date of loss is what the text is read for."""
    text = "Loss on 09/26/2024. Mail: may2024@example.com"

    redacted = mask_pii(
        text,
        [
            _span(text, "09/26/2024", "DATE_TIME"),
            _span(text, "may2024", "DATE_TIME"),
            _span(text, "may2024@example.com", "EMAIL"),
        ],
    )

    assert redacted == RedactedText(
        text="Loss on 09/26/2024. Mail: [EMAIL]", counts={"EMAIL": 1}
    )


@pytest.mark.parametrize(
    ("values", "masked", "counts"),
    [
        # One inside the other, and one that reaches past the other's end.
        (
            [("Leslie Guerrero, 66156 Mullins", "ADDRESS"), ("Leslie", "NAME")],
            "To [ADDRESS] Land.",
            {"ADDRESS": 1},
        ),
        (
            [("Leslie Guerrero, 66156", "NAME"), ("66156 Mullins Land", "ADDRESS")],
            "To [NAME].",
            {"NAME": 1},
        ),
        # A chain: the first and the last touch only through the middle one.
        (
            [
                ("Leslie Guerrero", "NAME"),
                ("Guerrero, 66156 Mullins", "ADDRESS"),
                ("Mullins Land", "NAME"),
            ],
            "To [ADDRESS].",
            {"ADDRESS": 1},
        ),
        # Side by side is not overlapping.
        (
            [("Leslie ", "NAME"), ("Guerrero", "USERNAME")],
            "To [NAME][USERNAME], 66156 Mullins Land.",
            {"NAME": 1, "USERNAME": 1},
        ),
    ],
)
def test_overlapping_values_become_one_named_after_the_longest(
    values: list[tuple[str, str]], masked: str, counts: dict[str, int]
) -> None:
    """Masked one by one, the rest of one value would stay readable."""
    text = "To Leslie Guerrero, 66156 Mullins Land."

    redacted = mask_pii(text, [_span(text, value, kind) for value, kind in values])

    assert redacted == RedactedText(text=masked, counts=counts)


def test_a_value_split_across_lines_goes_whole() -> None:
    """A form's boxes wrap an address and a policy number alike."""
    text = (
        "Address: 66156 Mullins Land\nPeterside, FL\nPolicy: PN 3831\n1873\nAmount: 5"
    )

    redacted = mask_pii(
        text, [_span(text, "66156 Mullins Land\nPeterside, FL", "ADDRESS")]
    )

    assert redacted == RedactedText(
        text="Address: [ADDRESS]\nPolicy: [POLICY_NUMBER]\nAmount: 5",
        counts={"ADDRESS": 1, "POLICY_NUMBER": 1},
    )


@pytest.mark.parametrize(
    "written",
    ["PN38311873", "pn38311873", "PN 3831-1873", "P-N 38 31 18 73", "PN\n38311873"],
)
def test_a_policy_number_is_found_however_it_is_written(written: str) -> None:
    """Comprehend has no such entity, so this one is ours to find."""
    assert mask_pii(f"| {written} |", []).text == "| [POLICY_NUMBER] |"


def test_a_policy_number_taken_for_something_else_is_masked_whole() -> None:
    """Its digits alone look like an account number."""
    text = "No. PN38311873."

    redacted = mask_pii(text, [_span(text, "38311873", "BANK_ACCOUNT_NUMBER")])

    assert redacted == RedactedText(
        text="No. [POLICY_NUMBER].", counts={"POLICY_NUMBER": 1}
    )


@pytest.mark.parametrize(
    "text",
    [
        "Loss on 09-26-2024",
        "Loss on 9-26-2024 1 pm",
        "Signed in FL 2024-09-26",
        "Loss on 09 26 2024",
        "Claim CLM-2026-000123",
        "Form ABC12345678",
        "Reference AB123456789",
        "Loss on 09/26/2024, $250,000.00",
    ],
)
def test_what_only_resembles_a_policy_number_stays(text: str) -> None:
    """Above all dates: two letters and eight digits is also "on" and a day."""
    assert mask_pii(text, []) == RedactedText(text=text, counts={})


def _mask_read(text: str, values: dict[FieldKey, str]) -> RedactedText:
    readings = {key: Reading(raw=raw, confidence=None) for key, raw in values.items()}
    return mask_pii(text, find_read_values(text, readings))


@pytest.mark.parametrize(
    ("text", "key", "raw", "masked"),
    [
        # Two that got through on the Golden Set's noisy scans.
        ("NO.93184747 [X]", FieldKey.POLICY_NUMBER, "93184747", "NO.[POLICY_NUMBER]"),
        ("**STATE: FL**", FieldKey.PROPERTY_STATE, "FL", "**STATE: [ADDRESS]**"),
        ("ANN LEE signed", FieldKey.POLICYHOLDER_NAME, "Ann Lee", "[NAME] signed"),
        ("(806) 555-0195", FieldKey.PHONE, "806.555.0195", "([PHONE]"),
        ("ann@ example.com", FieldKey.EMAIL, "ann@example.com", "[EMAIL]"),
        ("5 Oak\n**Lane**", FieldKey.PROPERTY_STREET, "5 Oak Lane", "[ADDRESS]**"),
        ("Lake Todd, Lake Todd", FieldKey.PROPERTY_CITY, "Lake Todd", "[ADDRESS], "),
        ("ZIP 20002", FieldKey.PROPERTY_ZIP, "20002", "ZIP [ADDRESS]"),
    ],
)
def test_a_value_read_as_a_personal_field_goes_wherever_it_stands(
    text: str, key: FieldKey, raw: str, masked: str
) -> None:
    """The detector overlooks some, above all in the text of a bad scan."""
    assert _mask_read(text, {key: raw}).text.startswith(masked)


@pytest.mark.parametrize(
    ("text", "key", "raw"),
    [
        ("Loss on 09/26/2024", FieldKey.DATE_OF_LOSS, "09/26/2024"),
        ("Paid $5,000.00", FieldKey.NET_AMOUNT_CLAIMED, "$5,000.00"),
        # Parts of a word, and a state's code that is a word when written small.
        ("FLOOD of 1200023", FieldKey.PROPERTY_ZIP, "20002"),
        ("FLOOD", FieldKey.PROPERTY_STATE, "FL"),
        ("water in the house", FieldKey.PROPERTY_STATE, "IN"),
        # Nothing to look for, and a tick.
        ("a - b", FieldKey.POLICYHOLDER_NAME, "-"),
        ("[X] Initial", FieldKey.POLICYHOLDER_NAME, "X"),
    ],
)
def test_what_is_no_personal_field_or_only_looks_like_one_stays(
    text: str, key: FieldKey, raw: str
) -> None:
    """The text is of use for what happened, when, and for how much."""
    assert _mask_read(text, {key: raw}) == RedactedText(text=text, counts={})


@given(data=st.data(), text=st.text(alphabet="abc \n", min_size=1, max_size=40))
def test_nothing_of_any_value_is_left(data: st.DataObject, text: str) -> None:
    """Whatever the spans, what remains is exactly the text outside them all."""
    bounds = st.integers(min_value=0, max_value=len(text) - 1)
    pairs = data.draw(st.lists(st.tuples(bounds, bounds), max_size=6))
    spans = [PiiSpan(kind="X", start=min(pair), end=max(pair) + 1) for pair in pairs]
    kept = "".join(
        character
        for place, character in enumerate(text)
        if not any(span.start <= place < span.end for span in spans)
    )

    redacted = mask_pii(text, spans)

    assert redacted.text.replace("[X]", "") == kept
    assert redacted.text.count("[X]") == sum(redacted.counts.values())


@pytest.mark.parametrize(("start", "end"), [(-1, 2), (3, 3), (5, 4)])
def test_a_span_covers_at_least_one_character(start: int, end: int) -> None:
    """Masking with any other one would repeat text, or hide nothing."""
    with pytest.raises(InvalidPiiSpanError, match=f"{start} to {end}"):
        PiiSpan(kind="NAME", start=start, end=end)
