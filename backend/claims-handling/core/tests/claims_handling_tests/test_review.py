"""The Adjuster's word on every field, and what doesn't add up on a Claim."""

from typing import TYPE_CHECKING

import pytest

from claims_handling.domain import (
    CrossCheck,
    CrossCheckWarning,
    Decision,
    FieldKey,
    FieldOrigin,
    FieldValue,
    IncompleteReviewError,
    ReviewedField,
    ValueOrigin,
    cross_check,
    review_fields,
)

from .builders import accept_all

if TYPE_CHECKING:
    from claims_handling.domain import FieldDecision

REQUIRED = {
    FieldKey.POLICY_NUMBER: "FL12345678",
    FieldKey.POLICYHOLDER_NAME: "Marisol Vance",
    FieldKey.PROPERTY_STATE: "FL",
    FieldKey.DATE_OF_LOSS: "2026-04-30",
    FieldKey.NET_AMOUNT_CLAIMED: "60790.55",
}


def _value(
    key: FieldKey,
    normalised: str | None,
    *,
    origin: FieldOrigin = FieldOrigin.EXTRACTION,
    raw: str | None = None,
) -> FieldValue:
    return FieldValue(
        key=key, origin=origin, raw=raw or normalised, normalised=normalised
    )


def _extracted(**others: str | None) -> tuple[FieldValue, ...]:
    """Every field of a document that has the required ones and ``others``."""
    found = {**dict.fromkeys(FieldKey), **REQUIRED}
    found |= {FieldKey(key): value for key, value in others.items()}
    return tuple(_value(key, value) for key, value in found.items())


def _by_key(fields: tuple[ReviewedField, ...]) -> dict[FieldKey, ReviewedField]:
    return {field.key: field for field in fields}


def _problems(
    values: tuple[FieldValue, ...], decisions: tuple[FieldDecision, ...]
) -> dict[str, str]:
    with pytest.raises(IncompleteReviewError) as caught:
        review_fields(values, decisions)
    return {p.field: p.code for p in caught.value.field_problems()}


def test_an_accepted_field_keeps_the_extracted_value() -> None:
    """Blank ones too: the document doesn't have them, and somebody looked."""
    reviewed = _by_key(review_fields(_extracted(), accept_all()))

    assert set(reviewed) == set(FieldKey)
    assert reviewed[FieldKey.POLICYHOLDER_NAME] == ReviewedField(
        key=FieldKey.POLICYHOLDER_NAME,
        decision=Decision.ACCEPT,
        value="Marisol Vance",
        origin=ValueOrigin.EXTRACTION,
    )
    assert reviewed[FieldKey.PHONE].value is None


def test_a_correction_is_read_like_the_document() -> None:
    """Corrected and extracted values are compared later, so one spelling."""
    reviewed = _by_key(
        review_fields(
            _extracted(phone="2395550142"),
            accept_all(net_amount_claimed="$1,250", phone="  "),
        )
    )

    assert reviewed[FieldKey.NET_AMOUNT_CLAIMED] == ReviewedField(
        key=FieldKey.NET_AMOUNT_CLAIMED,
        decision=Decision.CORRECT,
        value="1250.00",
        origin=ValueOrigin.ADJUSTER,
    )
    assert reviewed[FieldKey.PHONE].value is None


def test_a_typed_value_stands_where_the_document_has_none() -> None:
    """After a failed extraction, what the Adjuster typed is all there is."""
    typed = tuple(
        _value(key, text, origin=FieldOrigin.FORM) for key, text in REQUIRED.items()
    )

    reviewed = _by_key(review_fields(typed, accept_all()))

    assert (
        reviewed[FieldKey.POLICY_NUMBER].value,
        reviewed[FieldKey.POLICY_NUMBER].origin,
    ) == ("FL12345678", ValueOrigin.FORM)


def test_keeping_the_typed_value_over_the_documents_says_so() -> None:
    """It is a correction of the document, but nobody typed it anew."""
    values = (
        *_extracted(),
        _value(FieldKey.DATE_OF_LOSS, "2026-04-29", origin=FieldOrigin.FORM),
    )

    reviewed = _by_key(review_fields(values, accept_all(date_of_loss="04/29/2026")))

    kept = reviewed[FieldKey.DATE_OF_LOSS]
    assert (kept.decision, kept.value, kept.origin) == (
        Decision.CORRECT,
        "2026-04-29",
        ValueOrigin.FORM,
    )


def test_every_bad_field_is_named_once_with_its_reason() -> None:
    """The screen marks all of them, so nobody submits five times."""
    values = _extracted(policyholder_name=None, email="a@example.com")
    decisions = tuple(
        d
        for d in accept_all(date_of_loss="last week", property_state=" ", phone="12")
        if d.key is not FieldKey.EMAIL
    )

    assert _problems(values, decisions) == {
        "policyholder_name": "required",
        "property_state": "required",
        "phone": "unparsable",
        "email": "undecided",
        "date_of_loss": "unparsable",
    }


def test_a_failed_extraction_needs_exactly_the_five_required_fields() -> None:
    """The rest of the form may stay blank."""
    assert _problems((), accept_all()) == dict.fromkeys(REQUIRED, "required")


def test_text_nobody_could_read_is_blank_when_accepted() -> None:
    """An unreadable amount must not pass as one."""
    values = tuple(
        _value(v.key, None, raw="60,79?.55")
        if v.key is FieldKey.NET_AMOUNT_CLAIMED
        else v
        for v in _extracted()
    )

    assert _problems(values, accept_all()) == {"net_amount_claimed": "required"}


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (
            {
                "net_amount_claimed": "100.00",
                "coverage_a.amount_claimed": "60.00",
                "coverage_b.amount_claimed": "40.01",
            },
            [
                (
                    "net_amount_mismatch",
                    [
                        "net_amount_claimed",
                        "coverage_a.amount_claimed",
                        "coverage_b.amount_claimed",
                    ],
                )
            ],
        ),
        (
            {
                "coverage_b.amount_claimed": "100.01",
                "coverage_b.amount_of_coverage": "100.00",
            },
            [
                (
                    "claimed_above_coverage",
                    ["coverage_b.amount_claimed", "coverage_b.amount_of_coverage"],
                )
            ],
        ),
        (
            {"date_of_loss": "2026-04-30", "date_signed": "2026-04-29"},
            [("signed_before_loss", ["date_signed", "date_of_loss"])],
        ),
        # The form leaves a coverage nobody claims under blank.
        (
            {"net_amount_claimed": "60.00", "coverage_a.amount_claimed": "60.00"},
            [],
        ),
        (
            {
                "net_amount_claimed": "100.00",
                "coverage_a.amount_claimed": "60.00",
                "coverage_b.amount_claimed": "40.00",
                "coverage_a.amount_of_coverage": "60.00",
                "date_of_loss": "2026-04-30",
                "date_signed": "2026-04-30",
            },
            [],
        ),
        # Nothing to compare with is no contradiction.
        ({"net_amount_claimed": "100.00", "date_signed": "2026-04-30"}, []),
    ],
)
def test_values_that_contradict_each_other_are_pointed_out(
    values: dict[str, str], expected: list[tuple[str, list[str]]]
) -> None:
    """Each check names the fields to look at, the likeliest culprit first."""
    fields = [_value(FieldKey(key), text) for key, text in values.items()]

    assert cross_check(fields) == tuple(
        CrossCheckWarning(
            check=CrossCheck(check), fields=tuple(FieldKey(key) for key in keys)
        )
        for check, keys in expected
    )


def test_an_unreadable_amount_is_not_taken_for_zero() -> None:
    """A sum with a part missing would accuse the parts that are right."""
    fields = [
        _value(FieldKey.NET_AMOUNT_CLAIMED, "100.00"),
        _value(FieldKey.COVERAGE_A_AMOUNT_CLAIMED, "60.00"),
        _value(FieldKey.COVERAGE_B_AMOUNT_CLAIMED, None, raw="4?.00"),
    ]

    assert cross_check(fields) == ()
