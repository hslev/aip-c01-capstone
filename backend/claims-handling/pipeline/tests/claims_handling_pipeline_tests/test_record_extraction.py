"""What the failure path makes of the things Step Functions can catch."""

import json

import pytest

from claims_handling.application import ExtractionFailure
from claims_handling_pipeline.record_extraction import Caught


@pytest.mark.parametrize(
    ("error", "cause", "name"),
    [
        (
            "InvalidInput",
            json.dumps({"errorType": "InvalidInput", "errorMessage": "NotAPdfError"}),
            "NotAPdfError",
        ),
        ("UpstreamFailed", "ExtractionTimedOut", "ExtractionTimedOut"),
        (
            "Sandbox.Timedout",
            json.dumps({"errorMessage": "RequestId: 1 Error: Task timed out"}),
            "Sandbox.Timedout",
        ),
        ("Lambda.Unknown", "The cause could not be determined", "Lambda.Unknown"),
        ("States.Timeout", "", "States.Timeout"),
        ("States.TaskFailed", "[1]", "States.TaskFailed"),
        ("not a name", "", "Unknown"),
    ],
)
def test_a_caught_failure_is_logged_by_name(error: str, cause: str, name: str) -> None:
    """Names only: any other text might quote the document."""
    assert Caught.read({"error": error, "cause": cause}).name == name


@pytest.mark.parametrize(
    ("leaf", "failure"),
    [
        ("NotAPdfError", ExtractionFailure.NOT_A_PDF),
        ("TooManyPagesError", ExtractionFailure.TOO_MANY_PAGES),
        ("NotAProofOfLossError", ExtractionFailure.NOT_A_PROOF_OF_LOSS),
        ("UnreadableResultsError", ExtractionFailure.FAILED),
    ],
)
def test_a_caught_failure_means_something_to_the_adjuster(
    leaf: str, failure: ExtractionFailure
) -> None:
    """Three of them can be put right with another file; the rest is ours."""
    cause = json.dumps({"errorMessage": leaf})

    assert Caught.read({"error": "InvalidInput", "cause": cause}).failure is failure
