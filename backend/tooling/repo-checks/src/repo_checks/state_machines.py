"""State machine guard: error names that something can really raise (ADR 0003).

Step Functions compares ``Retry`` and ``Catch`` names with what a task raised, as
text. A misspelt one matches nothing, and only shows when a run that should have been
retried fails. Every ``infra/stacks/*/state_machines/*.asl.json`` is read. Rules:

- ``state-machine-invalid``: the file isn't JSON with ``States`` (placeholders of
  ``templatefile`` belong inside strings).
- ``state-machine-error-names``: a ``Retry`` or ``Catch`` names something that is
  neither a category of ADR 0003 nor an error of AWS's own, or a ``Fail`` state's
  ``Error`` is no category.

Run as ``python -m repo_checks.state_machines``: always the whole tree. Each violation
is one line ``<path>: <rule id>: <detail>``.
"""

import json
import sys
from typing import TYPE_CHECKING, Any

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

_DEFINITIONS = "infra/stacks/*/state_machines/*.asl.json"
# What `capstone_platform.task_error` names a task's failure after.
_CATEGORIES = frozenset(
    {
        "InvalidInput",
        "NotFound",
        "Conflict",
        "Forbidden",
        "Unavailable",
        "UpstreamFailed",
    }
)
# https://docs.aws.amazon.com/step-functions/latest/dg/concepts-error-handling.html
_AWS_ERRORS = frozenset(
    {
        "States.ALL",
        "States.DataLimitExceeded",
        "States.ExceedToleratedFailureThreshold",
        "States.HeartbeatTimeout",
        "States.Http.Socket",
        "States.ItemReaderFailed",
        "States.Permissions",
        "States.QueryEvaluationError",
        "States.ResultWriterFailed",
        "States.Runtime",
        "States.TaskFailed",
        "States.Timeout",
        # From the Lambda service, before or instead of our code.
        "Lambda.AWSLambdaException",
        "Lambda.SdkClientException",
        "Lambda.ServiceException",
        "Lambda.TooManyRequestsException",
        "Lambda.Unknown",
        "Sandbox.Timedout",
    }
)


def state_machine_violations(root: Path) -> list[str]:
    """Every unknown error name in a state machine under ``root``."""
    return [
        f"{path.relative_to(root)}: {violation}"
        for path in sorted(root.glob(_DEFINITIONS))
        for violation in _violations_in(path.read_text())
    ]


def _violations_in(definition: str) -> Iterator[str]:
    try:
        states = list(_all_states(json.loads(definition)))
    except AttributeError, KeyError, TypeError, ValueError:
        yield "state-machine-invalid: not JSON with States"
        return
    for name, state in states:
        for field in ("Retry", "Catch"):
            for rule in state.get(field, []):
                for error in rule["ErrorEquals"]:
                    if error not in _CATEGORIES | _AWS_ERRORS:
                        yield (
                            f"state-machine-error-names: {name}: {field} names"
                            f" {error!r}, which nothing raises (ADR 0003)"
                        )
        if state["Type"] == "Fail" and state.get("Error") not in _CATEGORIES:
            yield (
                f"state-machine-error-names: {name}: fails with"
                f" {state.get('Error')!r}, which is no category (ADR 0003)"
            )


def _all_states(machine: Mapping[str, Any]) -> Iterator[tuple[str, Mapping[str, Any]]]:
    for name, state in machine["States"].items():
        yield name, state
        nested = [*state.get("Branches", [])]
        nested += [state[key] for key in ("ItemProcessor",) if key in state]
        for inner in nested:
            yield from _all_states(inner)


def main() -> int:
    """Report violations for the whole repo; 1 if any."""
    violations = state_machine_violations(repo_root())
    for violation in violations:
        sys.stderr.write(violation + "\n")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["main", "state_machine_violations"]
