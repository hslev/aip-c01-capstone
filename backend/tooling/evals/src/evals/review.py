"""The Review an Adjuster who knows the truth submits, and the answer it must get."""

from http import HTTPStatus
from typing import TYPE_CHECKING

from contracts.claims_handling.api import (
    AcceptFieldRequest,
    CorrectFieldRequest,
    SubmitReviewRequest,
)
from evals.comparison import is_same

if TYPE_CHECKING:
    from contracts.claims_handling.api import (
        ClaimDetail,
        ClaimField,
        FieldDecision,
        FieldKey,
    )
    from evals.golden_set import GoldenCase, SourceField
    from evals.recording import Submission

# Evals' own copy of the rule: taken from the answer, it would prove nothing.
_REQUIRED: tuple[FieldKey, ...] = (
    "policy_number",
    "policyholder_name",
    "property_state",
    "date_of_loss",
    "net_amount_claimed",
)


def fields_read(detail: ClaimDetail) -> dict[FieldKey, ClaimField]:
    """What the document says according to the extraction."""
    return {f.field: f for f in detail.fields if f.origin == "extraction"}


def review_to_truth(case: GoldenCase, detail: ClaimDetail) -> SubmitReviewRequest:
    """Accept what was read rightly, and correct everything else to the truth."""
    read = fields_read(detail)
    return SubmitReviewRequest(
        fields={
            key: _decide(key, truth, read.get(key))
            for key, truth in case.record.fields.items()
        },
        upload_id=detail.upload_id,
        duplicate_acknowledged=detail.likely_duplicate is not None,
    )


def refused_fields(case: GoldenCase) -> frozenset[FieldKey]:
    """The fields a Review can't do without, but the document doesn't give."""
    return frozenset(key for key in _REQUIRED if case.record.fields[key].value is None)


def submission_failure(case: GoldenCase, submission: Submission) -> str | None:
    """What is wrong with the API's answer to the Review, or None."""
    refused = refused_fields(case)
    if not refused:
        if (submission.status, submission.state) == (HTTPStatus.OK, "reviewed"):
            return None
        return f"the Review got {_answer(submission)}, not 200 and reviewed"
    expected = {(f"/fields/{key}", "required") for key in refused}
    if (
        submission.status == HTTPStatus.UNPROCESSABLE_ENTITY
        and {(error.path, error.code) for error in submission.errors} == expected
    ):
        return None
    wanted = ", ".join(sorted(refused))
    return f"the Review got {_answer(submission)}, not a 422 for exactly {wanted}"


def _decide(
    key: FieldKey, truth: SourceField, read: ClaimField | None
) -> FieldDecision:
    value = None if read is None else read.normalised
    if truth.value is None:
        is_right = value is None
    else:
        is_right = value is not None and is_same(key, truth.value, value)
    if is_right:
        return AcceptFieldRequest(decision="accept")
    return CorrectFieldRequest(decision="correct", value=truth.value or "")


def _answer(submission: Submission) -> str:
    named = ", ".join(f"{error.path} {error.code}" for error in submission.errors)
    state = f" and {submission.state}" if submission.state else ""
    return f"{submission.status}{state}" + (f" ({named})" if named else "")
