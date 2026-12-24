"""The ``ReviewSignals`` port, in memory and on Step Functions."""

import json
import uuid
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, override

import pytest
from botocore.exceptions import EndpointConnectionError

from claims_handling.adapters import InMemoryReviewSignals
from claims_handling.adapters.step_functions import StepFunctionsReviewSignals
from claims_handling.application import (
    ClaimId,
    ReviewSignalFailedError,
    ReviewSignalUnavailableError,
    Unavailable,
    UpstreamFailed,
)

from .builders import token
from .refusals import raised, refusal, refusal_for

if TYPE_CHECKING:
    from claims_handling.application import ReviewSignals

    from .refusals import Failure

CLAIM_ID = ClaimId(uuid.uuid7())


class ReviewSignalsContract(ABC):
    """What ending a run promises, whichever way it ends."""

    @abstractmethod
    def signals(self, failure: Failure | None = None) -> ReviewSignals:
        """The port; with ``failure``, one that raises it whatever it is asked."""

    async def test_a_token_works_once(self) -> None:
        """The run it named is over, however it was told."""
        signals = self.signals()
        await signals.reviewed(CLAIM_ID, task_token=token("a"))
        await signals.superseded(CLAIM_ID, task_token=token("b"))

        for used in (token("a"), token("b")):
            with pytest.raises(ReviewSignalFailedError):
                await signals.reviewed(CLAIM_ID, task_token=used)
            with pytest.raises(ReviewSignalFailedError):
                await signals.superseded(CLAIM_ID, task_token=used)

    @pytest.mark.parametrize(
        "failure", [ReviewSignalUnavailableError, ReviewSignalFailedError]
    )
    async def test_both_ways_fail_with_the_ports_own_errors(
        self, failure: Failure
    ) -> None:
        """The use case goes on after these two, and after no other."""
        signals = self.signals(failure)

        with pytest.raises(failure):
            await signals.reviewed(CLAIM_ID, task_token=token("a"))
        with pytest.raises(failure):
            await signals.superseded(CLAIM_ID, task_token=token("a"))


class TestInMemoryReviewSignals(ReviewSignalsContract):
    """The fake of the use-case tests."""

    @override
    def signals(self, failure: Failure | None = None) -> ReviewSignals:
        """It raises what it is given."""
        return InMemoryReviewSignals(failure=raised(failure))


class TestStepFunctionsReviewSignals(ReviewSignalsContract):
    """The adapter, on a client that refuses as Step Functions does."""

    @override
    def signals(self, failure: Failure | None = None) -> ReviewSignals:
        """Throttled, or not allowed."""
        client = _StepFunctions(refusal_for(failure))
        return StepFunctionsReviewSignals(client=client)  # ty: ignore[invalid-argument-type] -- only the calls it makes (expires 2027-12-31)


class _StepFunctions:
    """The calls the adapter makes; a real token needs a real waiting run."""

    def __init__(self, error: Exception | None = None) -> None:
        self._error = error
        self.sent: list[dict[str, str]] = []

    def send_task_success(self, **request: str) -> None:
        if self._error is not None:
            raise self._error
        if any(request["taskToken"] == used["taskToken"] for used in self.sent):
            used_up = refusal("InvalidToken")
            raise used_up
        self.sent.append(request)

    send_task_failure = send_task_success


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
        (refusal("ThrottlingException"), Unavailable),
        (EndpointConnectionError(endpoint_url="states"), Unavailable),
        (refusal("TaskTimedOut"), UpstreamFailed),
        (refusal("InvalidToken"), UpstreamFailed),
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
