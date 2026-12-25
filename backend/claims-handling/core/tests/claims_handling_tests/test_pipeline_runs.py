"""The ``PipelineRuns`` port, in memory and on Step Functions."""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, override

import pytest
from botocore.exceptions import EndpointConnectionError

from claims_handling.adapters import InMemoryPipelineRuns
from claims_handling.adapters.step_functions import StepFunctionsPipelineRuns
from claims_handling.application import (
    PipelineRunsFailedError,
    PipelineRunsUnavailableError,
    Unavailable,
    UpstreamFailed,
)

from .refusals import raised, refusal, refusal_for

if TYPE_CHECKING:
    from claims_handling.application import PipelineRuns

    from .refusals import Failure

_RUN = "arn:aws:states:us-east-1:000000000000:execution:intake:run-1"


class PipelineRunsContract(ABC):
    """What stopping a run promises."""

    @abstractmethod
    def runs(self, failure: Failure | None = None) -> PipelineRuns:
        """The port; with ``failure``, one that raises it whatever it is asked."""

    async def test_stopping_twice_is_harmless(self) -> None:
        """A sweep that failed halfway starts over."""
        runs = self.runs()

        await runs.stop(_RUN)
        await runs.stop(_RUN)

    @pytest.mark.parametrize(
        "failure", [PipelineRunsUnavailableError, PipelineRunsFailedError]
    )
    async def test_a_run_that_goes_on_is_no_secret(self, failure: Failure) -> None:
        """The sweep keeps the Claim's row then."""
        with pytest.raises(failure):
            await self.runs(failure).stop(_RUN)


class TestInMemoryPipelineRuns(PipelineRunsContract):
    """The fake of the sweep's tests."""

    @override
    def runs(self, failure: Failure | None = None) -> PipelineRuns:
        """It raises what it is given."""
        runs = InMemoryPipelineRuns()
        runs.failure = raised(failure)
        return runs


class TestStepFunctionsPipelineRuns(PipelineRunsContract):
    """The adapter, on a client that refuses as Step Functions does."""

    @override
    def runs(self, failure: Failure | None = None) -> PipelineRuns:
        """Throttled, or not allowed."""
        return _runs(_StepFunctions(refusal_for(failure)))


class _StepFunctions:
    """The one call the adapter makes; Floci can't be made to fail it."""

    def __init__(self, error: Exception | None = None) -> None:
        self._error = error
        self.stopped: list[str] = []

    def stop_execution(self, *, executionArn: str, **_: str) -> None:  # noqa: N803 -- the SDK's name (expires 2027-12-31)
        if self._error is not None:
            raise self._error
        self.stopped.append(executionArn)


def _runs(client: _StepFunctions) -> StepFunctionsPipelineRuns:
    return StepFunctionsPipelineRuns(client=client)  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)


async def test_exactly_that_run_is_stopped() -> None:
    """Others of the same state machine belong to real Claims."""
    client = _StepFunctions()

    await _runs(client).stop(_RUN)

    assert client.stopped == [_RUN]


async def test_a_run_that_is_gone_needs_no_stopping() -> None:
    """Step Functions forgets a run after 90 days; the sweep must get past it."""
    await _runs(_StepFunctions(refusal("ExecutionDoesNotExist"))).stop(_RUN)


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (refusal("ThrottlingException"), Unavailable),
        (EndpointConnectionError(endpoint_url="states"), Unavailable),
        (refusal("AccessDeniedException"), UpstreamFailed),
    ],
)
async def test_a_failure_says_whether_to_ask_again(
    error: Exception, category: type[Exception]
) -> None:
    """The Claim keeps its row then."""
    with pytest.raises(category):
        await _runs(_StepFunctions(error)).stop(_RUN)
