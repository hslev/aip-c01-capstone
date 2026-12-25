"""Which error names a state machine may use."""

import json
from typing import TYPE_CHECKING

import pytest

from repo_checks.state_machines import state_machine_violations

if TYPE_CHECKING:
    from pathlib import Path


def _violations(root: Path, text: str) -> list[str]:
    folder = root / "infra/stacks/some/state_machines"
    folder.mkdir(parents=True)
    (folder / "flow.asl.json").write_text(text)
    return state_machine_violations(root)


def _machine(**state: object) -> str:
    return json.dumps({"States": {"Step": {"Type": "Task", **state}}})


@pytest.mark.parametrize("field", ["Retry", "Catch"])
def test_a_category_and_an_aws_error_may_be_named(tmp_path: Path, field: str) -> None:
    """Those are all that a task can fail with."""
    rules = [
        {"ErrorEquals": ["Unavailable", "Lambda.ServiceException"]},
        {"ErrorEquals": ["States.ALL"]},
    ]

    assert _violations(tmp_path, _machine(**{field: rules})) == []


@pytest.mark.parametrize("field", ["Retry", "Catch"])
@pytest.mark.parametrize(
    "error", ["ClaimsUnavailableError", "States.Al", "unavailable"]
)
def test_a_name_nothing_raises_is_reported(
    tmp_path: Path, field: str, error: str
) -> None:
    """A leaf's name is the likely mistake: it is what the log shows."""
    text = _machine(**{field: [{"ErrorEquals": [error]}]})

    (violation,) = _violations(tmp_path, text)

    assert "state-machine-error-names: Step" in violation
    assert error in violation


def test_states_inside_a_map_and_a_parallel_count_too(tmp_path: Path) -> None:
    """The nested ones run the same tasks."""
    inner = json.loads(_machine(Retry=[{"ErrorEquals": ["Oops"]}]))
    text = json.dumps(
        {
            "States": {
                "Each": {"Type": "Map", "ItemProcessor": inner},
                "Both": {"Type": "Parallel", "Branches": [inner]},
            }
        }
    )

    assert len(_violations(tmp_path, text)) == len(["Each", "Both"])


def test_a_run_fails_as_a_category(tmp_path: Path) -> None:
    """Whoever reads a failed run knows what the six names mean."""
    text = json.dumps({"States": {"Late": {"Type": "Fail", "Error": "TimedOut"}}})

    assert "is no category" in _violations(tmp_path, text)[0]


@pytest.mark.parametrize("text", ["{", "[]", "{}", '{"Seconds": ${seconds}}'])
def test_a_definition_nobody_can_parse_is_reported(tmp_path: Path, text: str) -> None:
    """It would pass unread otherwise."""
    assert "state-machine-invalid" in _violations(tmp_path, text)[0]
