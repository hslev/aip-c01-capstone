"""The ``PipelineRuns`` port on Step Functions."""

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from claims_handling.adapters.step_functions import StepFunctionsPipelineRuns
from claims_handling.application import Unavailable, UpstreamFailed

_RUN = "arn:aws:states:us-east-1:000000000000:execution:intake:run-1"


class _StepFunctions:
    """The one call the adapter makes; Floci can't be made to fail it."""

    def __init__(self, error: Exception | None = None) -> None:
        self._error = error
        self.stopped: list[str] = []

    def stop_execution(self, *, executionArn: str, **_: str) -> None:  # noqa: N803 -- the SDK's name (expires 2027-12-31)
        if self._error is not None:
            raise self._error
        self.stopped.append(executionArn)


def _refusal(code: str) -> ClientError:
    return ClientError(
        {
            "Error": {"Code": code, "Message": "planted"},
            "ResponseMetadata": {"HTTPStatusCode": 400},
        },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
        "StopExecution",
    )


def _runs(client: _StepFunctions) -> StepFunctionsPipelineRuns:
    return StepFunctionsPipelineRuns(client=client)  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)


async def test_exactly_that_run_is_stopped() -> None:
    """Others of the same state machine belong to real Claims."""
    client = _StepFunctions()

    await _runs(client).stop(_RUN)

    assert client.stopped == [_RUN]


async def test_a_run_that_is_gone_needs_no_stopping() -> None:
    """Step Functions forgets a run after 90 days; the sweep must get past it."""
    await _runs(_StepFunctions(_refusal("ExecutionDoesNotExist"))).stop(_RUN)


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (_refusal("ThrottlingException"), Unavailable),
        (EndpointConnectionError(endpoint_url="states"), Unavailable),
        (_refusal("AccessDeniedException"), UpstreamFailed),
    ],
)
async def test_a_failure_says_whether_to_ask_again(
    error: Exception, category: type[Exception]
) -> None:
    """The Claim keeps its row then."""
    with pytest.raises(category):
        await _runs(_StepFunctions(error)).stop(_RUN)
