"""Every suppression names its rule, says why and expires (#32, Story 36)."""

import datetime as dt
from typing import TYPE_CHECKING

import pytest

from repo_checks.repo import repo_root
from repo_checks.suppression_guard import suppression_violations

if TYPE_CHECKING:
    from pathlib import Path

_TODAY = dt.date(2027, 1, 1)
_TAIL = "-- fixed argv, no shell (expires 2027-06-30)"
_ISSUE = "https://github.com/hslev/aip-c01-capstone/issues/1"


def test_every_suppression_in_the_repo_names_a_rule_a_reason_and_a_future_expiry() -> (
    None
):
    """The real tree stays clean, so any new exception has to be a visible decision."""
    today = dt.datetime.now(tz=dt.UTC).date()

    assert suppression_violations(repo_root(), today=today) == []


@pytest.mark.parametrize(
    ("relative", "content", "expected"),
    [
        ("a.py", f"x = 1  # noqa: S603 {_TAIL}\n", None),
        ("a.py", "x = 1  # noqa -- why (expires 2027-06-30)\n", "suppression-no-rule"),
        ("a.py", "x = 1  # ty: ignore[call-arg]\n", "suppression-no-reason"),
        ("main.tf", f"# trivy:ignore:AWS-0089 {_TAIL}\n", None),
        ("main.tf", "# trivy:ignore:AWS-0089\n", "suppression-no-reason"),
        (
            "main.tf",
            "#trivy:ignore:AWS-0089 -- logs (expires 2026-12-01)\n",
            "suppression-expired",
        ),
        ("a.ts", f"// oxlint-disable-next-line react/no-danger {_TAIL}\n", None),
        (
            "a.tsx",
            "// oxlint-disable-next-line -- why (expires 2027-06-30)\n",
            "suppression-no-rule",
        ),
        (
            "a.ts",
            "/* oxlint-disable typescript/no-explicit-any -- why */\n",
            "suppression-no-expiry",
        ),
        (".trivyignore", "AWS-0089\n", "suppression-baseline-file"),
        (
            "audit-ignores.toml",
            '[[ignore]]\nid = "GHSA-aaaa-bbbb-cccc"\ntool = "uv"\n'
            'reason = "no fix yet; not reachable"\nexpires = 2027-03-01\n',
            None,
        ),
        (
            "audit-ignores.toml",
            '[[ignore]]\nid = "GHSA-aaaa-bbbb-cccc"\ntool = "uv"\n'
            "expires = 2027-03-01\n",
            "suppression-no-reason",
        ),
        (
            "audit-ignores.toml",
            '[[ignore]]\nid = "GHSA-aaaa-bbbb-cccc"\ntool = "bun"\n'
            'reason = "no fix yet"\nexpires = 2026-03-01\n',
            "suppression-expired",
        ),
        (
            "audit-ignores.toml",
            '[[ignore]]\nid = "PASS_ROLE_WITH_STAR_IN_RESOURCE"\n'
            'tool = "iam-validator"\nresources = ["aws_iam_role_policy.x"]\n'
            'reason = "scoped by tag"\nexpires = 2027-03-01\n',
            None,
        ),
        (
            "audit-ignores.toml",
            '[[ignore]]\nid = "PASS_ROLE_WITH_STAR_IN_RESOURCE"\n'
            'tool = "iam-validator"\nreason = "scoped by tag"\n'
            "expires = 2027-03-01\n",
            "suppression-no-rule",
        ),
        (
            "test_a.py",
            f'import pytest\n\n@pytest.mark.skip(reason="quarantine: {_ISSUE} '
            '-- races the clock (expires 2027-02-01)")\n'
            "def test_x() -> None:\n    pass\n",
            None,
        ),
        (
            "test_a.py",
            'import pytest\n\n@pytest.mark.skip(reason="flaky")\n'
            "def test_x() -> None:\n    pass\n",
            "suppression-quarantine",
        ),
        (
            "a.test.ts",
            f"// quarantine: {_ISSUE} -- races the clock (expires 2027-02-01)\n"
            'test.skip("x", () => {});\n',
            None,
        ),
        ("a.test.ts", 'test.skip("x", () => {});\n', "suppression-quarantine"),
    ],
)
def test_suppression_forms_across_tools(
    tmp_path: Path, relative: str, content: str, expected: str | None
) -> None:
    """Ruff, Trivy, Oxlint, audit ignores and quarantined tests share one contract."""
    (tmp_path / relative).write_text(content)

    problems = suppression_violations(tmp_path, today=_TODAY)

    if expected is None:
        assert problems == []
    else:
        assert len(problems) == 1, problems
        assert f": {expected}:" in problems[0], problems
