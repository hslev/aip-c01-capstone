"""The ``ReviewSignals`` port on Step Functions."""

import json
import uuid

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from claims_handling.adapters.step_functions import StepFunctionsReviewSignals
from claims_handling.application import ClaimId, Unavailable, UpstreamFailed

from .builders import token


class _StepFunctions:
    """The calls the adapter makes; a real token needs a real waiting run."""

    def __init__(self, error: Exception | None = None) -> None:
        self._error = error
        self.sent: list[dict[str, str]] = []

    def send_task_success(self, **request: str) -> None:
        if self._error is not None:
            raise self._error
        self.sent.append(request)

    send_task_failure = send_task_success


def _refusal(code: str) -> ClientError:
    return ClientError(
        {
            "Error": {"Code": code, "Message": token("planted")},
            "ResponseMetadata": {"HTTPStatusCode": 400},
        },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
        "SendTaskSuccess",
    )


async def test_the_run_goes_on_with_nothing_but_the_claims_id() -> None:
    """Its history keeps the output for 90 days."""
    client, claim_id = _StepFunctions(), ClaimId(uuid.uuid7())
    signals = StepFunctionsReviewSignals(client=client)  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)

    await signals.reviewed(claim_id, task_token=token("t"))

    (sent,) = client.sent
    assert sent["taskToken"] == token("t")
    assert json.loads(sent["output"]) == {"claim_id": str(claim_id)}


async def test_a_superseded_run_fails_with_the_error_its_machine_catches() -> None:
    """A Conflict is no failure to whoever replaced the document."""
    client = _StepFunctions()
    signals = StepFunctionsReviewSignals(client=client)  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)

    await signals.superseded(ClaimId(uuid.uuid7()), task_token=token("t"))

    assert client.sent == [
        {
            "taskToken": token("t"),
            "error": "Conflict",
            "cause": "ProofOfLossSuperseded",
        }
    ]


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (_refusal("ThrottlingException"), Unavailable),
        (EndpointConnectionError(endpoint_url="states"), Unavailable),
        (_refusal("TaskTimedOut"), UpstreamFailed),
        (_refusal("InvalidToken"), UpstreamFailed),
    ],
)
async def test_a_failure_says_whether_to_ask_again(
    error: Exception, category: type[Exception]
) -> None:
    """And never quotes the token."""
    signals = StepFunctionsReviewSignals(
        client=_StepFunctions(error)  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)
    )

    with pytest.raises(category) as caught:
        await signals.reviewed(ClaimId(uuid.uuid7()), task_token=token("planted"))
    assert "planted" not in str(caught.value)
