"""`//:audit` skips exactly the advisories `audit-ignores.toml` lists for each tool."""

from typing import TYPE_CHECKING

from repo_checks.audit_ignores import ignore_flags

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
