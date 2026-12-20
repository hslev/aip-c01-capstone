"""Standards files follow the rule template, so every rule ID cites one rule."""

from typing import TYPE_CHECKING

from repo_checks.repo import repo_root
from repo_checks.standards import standard_rules, standards_violations

if TYPE_CHECKING:
    from pathlib import Path

_RULE = "- **`{id}`** · A rule.\n  - *Why:* a reason.\n  - *Enforced:* review\n"


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_the_repo_standards_follow_the_template() -> None:
    """Keeps the four real standards files citable by ID."""
    assert standards_violations(repo_root()) == []


def test_well_formed_rules_are_read_with_their_fixtures(tmp_path: Path) -> None:
    """The ADR guard and review cite rules from this index, so it must be complete."""
    (tmp_path / "backend/tooling/repo-checks/planted/some-fixture").mkdir(parents=True)
    _write(
        tmp_path,
        "CODING_STANDARDS.md",
        "# Standards\n\n- [Backend](./backend/CODING_STANDARDS.md): pointer\n\n"
        "- **`first-rule`** · A rule.\n"
        "  - *Why:* a reason.\n"
        "  - *Enforced:* a gate · fixture `planted/some-fixture`\n",
    )
    _write(tmp_path, "backend/CODING_STANDARDS.md", _RULE.format(id="second-rule"))

    rules = standard_rules(tmp_path)

    assert sorted(rules) == ["first-rule", "second-rule"]
    assert rules["first-rule"].fixtures == ("some-fixture",)
    assert standards_violations(tmp_path) == []


def test_an_id_used_twice_across_files_is_a_violation(tmp_path: Path) -> None:
    """Two rules behind one ID would make every citation of it ambiguous."""
    _write(tmp_path, "CODING_STANDARDS.md", _RULE.format(id="same-id"))
    _write(tmp_path, "infra/CODING_STANDARDS.md", _RULE.format(id="same-id"))

    [violation] = standards_violations(tmp_path)

    assert violation.startswith("infra/CODING_STANDARDS.md:1: standards-duplicate-id")


def test_a_rule_without_a_why_is_a_violation(tmp_path: Path) -> None:
    """A rule nobody can justify can't be weighed when it gets in the way."""
    _write(
        tmp_path,
        "CODING_STANDARDS.md",
        "- **`no-why`** · A rule.\n  - *Enforced:* review\n",
    )

    assert standards_violations(tmp_path) == [
        "CODING_STANDARDS.md:1: standards-missing-why: rule `no-why` has no *Why:* line"
    ]


def test_a_rule_without_an_enforced_line_is_a_violation(tmp_path: Path) -> None:
    """Without it, nobody knows whether a tool or review holds the rule."""
    _write(
        tmp_path,
        "CODING_STANDARDS.md",
        "- **`no-gate`** · A rule.\n  - *Why:* a reason.\n",
    )

    [violation] = standards_violations(tmp_path)

    assert "standards-missing-enforced" in violation


def test_a_fixture_that_does_not_exist_is_a_violation(tmp_path: Path) -> None:
    """A rule claiming a fixture that's gone claims a proof that doesn't exist."""
    _write(
        tmp_path,
        "CODING_STANDARDS.md",
        "- **`ghost`** · A rule.\n  - *Why:* a reason.\n"
        "  - *Enforced:* a gate · fixture `planted/missing-fixture`\n",
    )

    [violation] = standards_violations(tmp_path)

    assert "standards-unknown-fixture" in violation
    assert "missing-fixture" in violation


def test_a_bold_bullet_without_a_kebab_case_id_is_a_violation(tmp_path: Path) -> None:
    """A rule that has no ID can't be cited, so it slips past review."""
    _write(
        tmp_path,
        "CODING_STANDARDS.md",
        "- **Not an ID** · A rule.\n  - *Why:* a reason.\n  - *Enforced:* review\n",
    )

    [violation] = standards_violations(tmp_path)

    assert "standards-malformed-rule" in violation


def test_rules_inside_code_fences_are_examples_not_rules(tmp_path: Path) -> None:
    """The rule-format example in the root file must not count as a rule."""
    _write(
        tmp_path,
        "CODING_STANDARDS.md",
        "```md\n- **`slug-id`** · The rule.\n```\n" + _RULE.format(id="slug-id"),
    )

    assert standards_violations(tmp_path) == []
    assert list(standard_rules(tmp_path)) == ["slug-id"]
