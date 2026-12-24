"""What the failure path makes of the things Step Functions can catch."""

import json

import pytest

from claims_handling_pipeline.record_extraction import error_name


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
def test_a_caught_failure_is_stored_as_a_name(
    error: str, cause: str, name: str
) -> None:
    """Names only: any other text might quote the document."""
    assert error_name({"error": error, "cause": cause}) == name
