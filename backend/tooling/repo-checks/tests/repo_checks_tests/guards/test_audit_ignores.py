"""`//:audit` skips exactly the advisories `audit-ignores.toml` lists for each tool."""

from typing import TYPE_CHECKING

from repo_checks.audit_ignores import iam_validator_ignores, ignore_flags

if TYPE_CHECKING:
    from pathlib import Path


def test_each_tool_gets_only_its_own_ignores(tmp_path: Path) -> None:
    """A uv advisory id must never silence bun's audit, and the reverse."""
    (tmp_path / "audit-ignores.toml").write_text(
        '[[ignore]]\nid = "GHSA-uvuv-uvuv-uvuv"\ntool = "uv"\n'
        'reason = "no fix"\nexpires = 2027-03-01\n'
        '[[ignore]]\nid = "GHSA-bunb-bunb-bunb"\ntool = "bun"\n'
        'reason = "no fix"\nexpires = 2027-03-01\n'
    )

    assert ignore_flags(tmp_path, "uv") == ["--ignore=GHSA-uvuv-uvuv-uvuv"]
    assert ignore_flags(tmp_path, "bun") == ["--ignore=GHSA-bunb-bunb-bunb"]


def test_no_ignore_file_means_no_flags(tmp_path: Path) -> None:
    """Without exceptions the audit fails on every advisory."""
    assert ignore_flags(tmp_path, "uv") == []


def test_iam_validator_ignores_name_a_finding_on_exact_policy_addresses(
    tmp_path: Path,
) -> None:
    """A validator exception covers one finding code on the listed policies only."""
    (tmp_path / "audit-ignores.toml").write_text(
        '[[ignore]]\nid = "GHSA-uvuv-uvuv-uvuv"\ntool = "uv"\n'
        'reason = "no fix"\nexpires = 2027-03-01\n'
        '[[ignore]]\nid = "PASS_ROLE_WITH_STAR_IN_RESOURCE"\n'
        'tool = "iam-validator"\n'
        'resources = ["module.a.aws_iam_role_policy.x", "aws_iam_role.y"]\n'
        'reason = "scoped by tag"\nexpires = 2027-03-01\n'
    )

    code = "PASS_ROLE_WITH_STAR_IN_RESOURCE"
    assert iam_validator_ignores(tmp_path) == [
        {"code": code, "policyName": "module.a.aws_iam_role_policy.x"},
        {"code": code, "policyName": "aws_iam_role.y"},
    ]
