"""Ending the Step Functions runs that wait for a Review."""

import asyncio
import json
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from claims_handling.adapters.aws_errors import is_transient
from claims_handling.application import (
    PipelineRunsFailedError,
    PipelineRunsUnavailableError,
    ReviewSignalFailedError,
    ReviewSignalUnavailableError,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from types_boto3_stepfunctions import SFNClient

    from claims_handling.domain import ClaimId

_DEPENDENCY = "step-functions"

# The state machine ends a run that fails with it as a success.
SUPERSEDED_ERROR = "Conflict"


def connect_to_step_functions(*, region: str) -> SFNClient:
    """Build the one Step Functions client of a cold start."""
    return boto3.session.Session().client(
        "stepfunctions",
        region_name=region,
        config=Config(
            connect_timeout=1,
            read_timeout=3,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


class StepFunctionsReviewSignals:
    """Implements ``ReviewSignals`` with the task token of the waiting state."""

    def __init__(self, *, client: SFNClient) -> None:
        """Take the client; a token names its run by itself."""
        self._client = client

    async def reviewed(self, claim_id: ClaimId, *, task_token: str) -> None:
        """End the waiting state with the Claim's id, which its history may hold."""
        await _send(
            self._client.send_task_success,
            taskToken=task_token,
            output=json.dumps({"claim_id": str(claim_id)}),
        )

    async def superseded(self, claim_id: ClaimId, *, task_token: str) -> None:  # noqa: ARG002 -- the token alone names the run (expires 2027-12-31)
        """Fail the waiting state with the one error its state machine catches."""
        await _send(
            self._client.send_task_failure,
            taskToken=task_token,
            error=SUPERSEDED_ERROR,
            cause="ProofOfLossSuperseded",
        )


class StepFunctionsPipelineRuns:
    """Implements ``PipelineRuns``."""

    def __init__(self, *, client: SFNClient) -> None:
        """Take the client; an ARN names its state machine too."""
        self._client = client

    async def stop(self, execution_arn: str) -> None:
        """Abort it, which counts as neither failed nor timed out in the alarms."""
        try:
            await asyncio.to_thread(
                self._client.stop_execution,
                executionArn=execution_arn,
                error="ClaimRemoved",
            )
        except ClientError as error:
            if error.response["Error"].get("Code") == "ExecutionDoesNotExist":
                return
            if is_transient(error):
                raise PipelineRunsUnavailableError(dependency=_DEPENDENCY) from error
            raise PipelineRunsFailedError(dependency=_DEPENDENCY) from error
        except BotoCoreError as error:
            raise PipelineRunsUnavailableError(dependency=_DEPENDENCY) from error


async def _send(call: Callable[..., object], **request: str) -> None:
    try:
        await asyncio.to_thread(call, **request)
    except ClientError as error:
        if is_transient(error):
            raise ReviewSignalUnavailableError(dependency=_DEPENDENCY) from error
        raise ReviewSignalFailedError(dependency=_DEPENDENCY) from error
    except BotoCoreError as error:
        raise ReviewSignalUnavailableError(dependency=_DEPENDENCY) from error
