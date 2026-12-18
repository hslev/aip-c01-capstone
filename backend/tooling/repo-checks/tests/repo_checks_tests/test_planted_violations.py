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
    result = violation.run()

    assert result.exit_code != 0, result.output
    assert violation.rule in result.output, result.output
