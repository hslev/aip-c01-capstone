"""Every gate must turn red on a planted violation and name the broken rule.

Each directory under ``planted/`` is one fixture; see ``repo_checks.planted``.
"""

import pytest

from repo_checks.planted import PlantedViolation, all_planted_violations

# Unmarked (so `check` runs it) but drives mise in a scratch repo: well past the
# 1 s unit budget.
pytestmark = pytest.mark.timeout(600)


@pytest.mark.parametrize("violation", all_planted_violations(), ids=lambda v: v.name)
def test_planted_violation_fails_its_gate_naming_the_rule(
    violation: PlantedViolation,
) -> None:
    """The fixture's gate exits non-zero and its output names the rule."""
    result = violation.run()

    assert result.exit_code != 0, result.output
    assert violation.rule in result.output, result.output


@pytest.mark.parametrize(
    "violation",
    [v for v in all_planted_violations() if v.hook is not None],
    ids=lambda v: v.name,
)
def test_planted_violation_fails_its_pre_commit_hook_naming_the_rule(
    violation: PlantedViolation,
) -> None:
    """The fixture's prek hook rejects the staged files and names the rule."""
    result = violation.run_hook()

    assert result.exit_code != 0, result.output
    assert violation.rule in result.output, result.output
