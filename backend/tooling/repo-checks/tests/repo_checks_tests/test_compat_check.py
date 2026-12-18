"""`//:compat-check` blocks breaking event-schema changes, lets additive ones pass.

Consumers deploy independently, so a removed property breaks them silently;
an optional addition must pass or every evolution would need a new version.
"""

import json
from typing import TYPE_CHECKING, Any

import pytest

from repo_checks.scratch import scratch_repo

if TYPE_CHECKING:
    from collections.abc import Callable

    from repo_checks.scratch import RunResult

# Drives mise, git and oasdiff in a scratch repo: well past the 1 s unit budget.
pytestmark = pytest.mark.timeout(600)

_SCHEMA = "backend/shared/contracts/schemas/example.v1.json"

# Parsed JSON: the tests poke known paths of the example schema.
type Schema = dict[str, Any]


def _compat_check_after(edit: Callable[[Schema], None]) -> RunResult:
    """Commit the clean tree, apply ``edit`` to the example schema, run the check."""
    with scratch_repo(committed=True) as repo:
        path = repo.path / _SCHEMA
        schema = json.loads(path.read_text())
        edit(schema)
        path.write_text(json.dumps(schema, indent=2))
        return repo.run("compat-check", env={"COMPAT_BASE": "HEAD"})


def test_removing_a_property_fails_compat_check() -> None:
    """A consumer reading the removed field would break."""

    def remove_amount(schema: Schema) -> None:
        del schema["properties"]["amount_cents"]
        schema["required"] = ["example_id"]

    result = _compat_check_after(remove_amount)

    assert result.exit_code != 0, result.output
    assert "amount_cents" in result.output, result.output


def test_adding_an_optional_property_passes_compat_check() -> None:
    """Tolerant readers ignore unknown fields, so an optional addition is safe."""

    def add_optional(schema: Schema) -> None:
        schema["properties"]["note"] = {"title": "Note", "type": "string"}

    result = _compat_check_after(add_optional)

    assert result.exit_code == 0, result.output
