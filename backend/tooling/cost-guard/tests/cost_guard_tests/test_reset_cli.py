"""The manual reset asks the deployed guard to lift the deny and reports failure loudly.

The Lambda API is stubbed with botocore's Stubber, which validates requests and
responses against the service model (moto runs Lambda code only in Docker).
"""

import io
import json
from typing import cast

import boto3
import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from cost_guard.entrypoints.reset_cli import (
    LambdaInvoker,
    ResetFailedError,
    request_reset,
)

FUNCTION = "aip-c01-capstone-dev-cost-guard"
# No moto server here, so the root conftest's moto budget doesn't apply, but
# building a botocore client takes seconds under a full parallel `check`:
# same budget, set explicitly.
AWS_CLIENT_TIMEOUT = pytest.mark.timeout(30)


def _payload(body: object) -> StreamingBody:
    raw = json.dumps(body).encode()
    return StreamingBody(io.BytesIO(raw), len(raw))


def _stubbed_lambda(response: dict[str, object]) -> tuple[LambdaInvoker, Stubber]:
    client = boto3.session.Session().client("lambda")
    stubber = Stubber(client)
    stubber.add_response(
        "invoke",
        response,
        {
            "FunctionName": FUNCTION,
            "InvocationType": "RequestResponse",
            "Payload": b'{"action": "reset"}',
        },
    )
    # No Lambda type stubs are installed; the real client has this invoke().
    return cast("LambdaInvoker", client), stubber


@AWS_CLIENT_TIMEOUT
def test_reset_invokes_the_guard_synchronously_and_returns_what_it_released() -> None:
    """The operator sees which roles got their deny lifted, from one blocking call."""
    result = {"action": "reset", "changed": ["aip-c01-capstone-dev-api"], "failed": []}
    client, stubber = _stubbed_lambda(
        {"StatusCode": 200, "ExecutedVersion": "$LATEST", "Payload": _payload(result)}
    )

    with stubber:
        assert request_reset(client, FUNCTION) == result

    stubber.assert_no_pending_responses()


@AWS_CLIENT_TIMEOUT
def test_a_reset_that_raised_in_the_guard_fails_with_its_error() -> None:
    """A partial reset must not look like success: some roles may still be denied."""
    error = {
        "errorType": "KillSwitchIncompleteError",
        "errorMessage": "failed for roles: a",
    }
    client, stubber = _stubbed_lambda(
        {"StatusCode": 200, "FunctionError": "Unhandled", "Payload": _payload(error)}
    )

    with stubber, pytest.raises(ResetFailedError, match="KillSwitchIncompleteError"):
        request_reset(client, FUNCTION)
