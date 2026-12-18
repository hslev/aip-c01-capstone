"""``cost-guard-reset``: the only way to lift the deny.

Run it as ``mise run //infra:cost-guard:reset``.

Invokes the deployed guard with ``{"action": "reset"}`` and waits for it, so the
operator sees which roles were released, or a non-zero exit if any were not.
Needs AWS credentials that may invoke the function (the owner's SSO role: it
carries no Project tag, so the deny never reaches it).
"""

import argparse
import json
import sys
from typing import TYPE_CHECKING, Any, Protocol

import boto3
from botocore.config import Config

if TYPE_CHECKING:
    from collections.abc import Mapping


class ResetFailedError(RuntimeError):
    """The guard raised: some roles may still carry the deny."""


class LambdaInvoker(Protocol):
    """The slice of a boto3 Lambda client the reset uses."""

    def invoke(self, **kwargs: str | bytes) -> Mapping[str, Any]:
        """Invoke a function (``lambda:InvokeFunction``)."""
        ...


def request_reset(client: LambdaInvoker, function_name: str) -> dict[str, Any]:
    """Run the guard's reset synchronously and return its result.

    Raises:
        ResetFailedError: the guard's reset raised (e.g. a role could not be changed).
    """
    response = client.invoke(
        FunctionName=function_name,
        InvocationType="RequestResponse",
        Payload=b'{"action": "reset"}',
    )
    body = response["Payload"].read().decode()
    if "FunctionError" in response:
        msg = f"cost-guard reset failed in {function_name}: {body}"
        raise ResetFailedError(msg)
    return json.loads(body)


def main(argv: list[str] | None = None) -> int:
    """Reset the named guard and print its result as JSON."""
    parser = argparse.ArgumentParser(prog="cost-guard-reset", description=__doc__)
    parser.add_argument(
        "--function-name", required=True, help="the deployed cost-guard Lambda"
    )
    args = parser.parse_args(argv)
    # The guard may take up to its 60 s timeout; no retries, so a slow reset is
    # reported instead of silently run twice.
    config = Config(
        read_timeout=90, retries={"mode": "standard", "total_max_attempts": 1}
    )
    client = boto3.session.Session().client("lambda", config=config)
    try:
        result = request_reset(client, args.function_name)
    except ResetFailedError as error:
        print(error, file=sys.stderr)  # noqa: T201 -- CLI output (expires 2027-12-31)
        return 1
    print(json.dumps(result, indent=2))  # noqa: T201 -- CLI output (expires 2027-12-31)
    return 0
