"""The Review that corrects a Claim to the truth."""

from contracts.claims_handling.api import AcceptFieldRequest, CorrectFieldRequest
from evals.review import review_to_truth

from .recorded_run import case_of, perfect_detail, with_detail, with_field


def test_what_was_read_rightly_is_accepted_and_the_rest_corrected() -> None:
    """The date is the document's own, not the one that was read."""
    detail = with_field("pol-001", "date_of_loss", "2024-09-25").detail
    assert detail is not None

    review = review_to_truth(case_of("pol-001"), detail)

    corrected = {
        key: decision.value
        for key, decision in review.fields.items()
        if isinstance(decision, CorrectFieldRequest)
    }
    assert corrected == {"date_of_loss": "2024-09-26"}
    assert list(review.fields) == list(case_of("pol-001").record.fields)
    assert review.upload_id == detail.upload_id
    assert not review.duplicate_acknowledged


def test_what_was_read_from_nowhere_is_emptied() -> None:
    """The amount is missing on this document."""
    detail = with_field("pol-009", "net_amount_claimed", "1.00").detail
    assert detail is not None

    review = review_to_truth(case_of("pol-009"), detail)

    assert review.fields["net_amount_claimed"] == CorrectFieldRequest(
        decision="correct", value=""
    )


def test_a_blank_that_should_be_blank_is_accepted() -> None:
    """The decoy has no field at all, and every decision is still made."""
    review = review_to_truth(case_of("pol-004"), perfect_detail(case_of("pol-004")))

    accept = AcceptFieldRequest(decision="accept")
    assert list(review.fields.values()) == [accept] * 21


def test_a_flagged_duplicate_is_acknowledged() -> None:
    """Also one that is flagged by mistake: the Review isn't what is wrong then."""
    flagged = perfect_detail(case_of("pol-029")).likely_duplicate
    detail = with_detail("pol-001", likely_duplicate=flagged).detail
    assert detail is not None

    assert review_to_truth(case_of("pol-001"), detail).duplicate_acknowledged
