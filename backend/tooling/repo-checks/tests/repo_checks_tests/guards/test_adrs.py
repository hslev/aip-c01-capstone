"""ADRs carry a header that says where they apply, and the sections their kind needs."""

from typing import TYPE_CHECKING

from repo_checks.adrs import adr_violations
from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from pathlib import Path

_STANDARDS = (
    "- **`known-rule`** · A rule.\n  - *Why:* a reason.\n  - *Enforced:* review\n"
)


def _repo(root: Path) -> Path:
    (root / "backend/shared/platform").mkdir(parents=True)
    (root / "CODING_STANDARDS.md").write_text(_STANDARDS)
    return root


_HEADER = {
    "name": "pick-a-thing",
    "description": "Read before picking.",
    "type": "backend",
    "kind": "rule",
    "scope": "[backend/*/*]",
}


def _adr(
    root: Path,
    relative: str = "docs/adr/0001-pick-a-thing.md",
    body: str = "## Rules\n\n- `known-rule`\n",
    **header: str,
) -> None:
    """Write an ADR whose header is the defaults, overridden by ``header``."""
    fields = _HEADER | {key.rstrip("_"): value for key, value in header.items()}
    lines = "".join(f"{key}: {value}\n" for key, value in fields.items())
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{lines}---\n\n# Pick a thing\n\n{body}")


def _rules(violations: list[str]) -> list[str]:
    return [v.split(": ")[1] for v in violations]


def test_the_repo_adrs_follow_the_format() -> None:
    """Keeps every real ADR findable by scope and true to its template."""
    assert adr_violations(repo_root()) == []


def test_a_well_formed_adr_of_each_kind_passes(tmp_path: Path) -> None:
    """The guard must not block ADRs that follow the template."""
    root = _repo(tmp_path)
    _adr(root)
    _adr(
        root,
        "docs/adr/0002-use-a-tool.md",
        name="use-a-tool",
        kind="choice",
        body="## Considered Options\n\n- **Other.**\n\n## Revisit when\n\n- never\n",
    )
    _adr(
        root,
        "docs/contexts/claims-handling/adr/0001-claim-shape.md",
        name="claim-shape",
        type_="context",
        kind="shape",
        body="## Layout\n\n```\ntree\n```\n",
    )

    assert adr_violations(root) == []


def test_a_name_that_is_not_the_filename_slug_is_a_violation(tmp_path: Path) -> None:
    """A name that drifts from the file can't be used to find the file."""
    root = _repo(tmp_path)
    _adr(root, name="something-else")

    assert _rules(adr_violations(root)) == ["adr-name-mismatch"]


def test_a_missing_header_is_a_violation(tmp_path: Path) -> None:
    """Without a header, review can't tell when the ADR applies."""
    root = _repo(tmp_path)
    (root / "docs/adr").mkdir(parents=True)
    (root / "docs/adr/0001-bare.md").write_text("# Bare\n\nJust prose.\n")

    assert _rules(adr_violations(root)) == ["adr-missing-header"]


def test_an_unknown_type_is_a_violation(tmp_path: Path) -> None:
    """The type names an area of the repo; anything else places it nowhere."""
    root = _repo(tmp_path)
    _adr(root, type_="database")

    assert _rules(adr_violations(root)) == ["adr-bad-type"]


def test_an_unknown_kind_is_a_violation(tmp_path: Path) -> None:
    """The kind picks the template; an unknown one has no required sections."""
    root = _repo(tmp_path)
    _adr(root, kind="essay")

    assert _rules(adr_violations(root)) == ["adr-bad-kind"]


def test_a_scope_glob_matching_nothing_is_a_violation(tmp_path: Path) -> None:
    """A scope that matches no path never brings the ADR into a review."""
    root = _repo(tmp_path)
    _adr(root, scope="[backend/*/*, nowhere/*]")

    [violation] = adr_violations(root)

    assert "adr-scope-unmatched" in violation
    assert "nowhere/*" in violation


def test_a_context_adr_outside_a_context_folder_is_a_violation(tmp_path: Path) -> None:
    """Context decisions sit with their context, so readers know where to look."""
    root = _repo(tmp_path)
    _adr(root, type_="context")

    assert _rules(adr_violations(root)) == ["adr-wrong-folder"]


def test_a_system_adr_inside_a_context_folder_is_a_violation(tmp_path: Path) -> None:
    """A system-wide decision hidden in one context is missed by the others."""
    root = _repo(tmp_path)
    _adr(root, "docs/contexts/claims-handling/adr/0001-pick-a-thing.md")

    assert _rules(adr_violations(root)) == ["adr-wrong-folder"]


def test_a_choice_without_its_required_sections_is_a_violation(tmp_path: Path) -> None:
    """A choice must say what lost and when to reconsider, or it gets re-litigated."""
    root = _repo(tmp_path)
    _adr(root, kind="choice", body="## Decision\n\nWe picked it.\n")

    assert _rules(adr_violations(root)) == ["adr-missing-section"] * 2


def test_a_rule_id_no_standards_file_defines_is_a_violation(tmp_path: Path) -> None:
    """An ADR pointing at a rule that doesn't exist enforces nothing."""
    root = _repo(tmp_path)
    _adr(root, body="## Rules\n\n- `known-rule`\n- `ghost-rule`\n")

    [violation] = adr_violations(root)

    assert "adr-unknown-rule" in violation
    assert "ghost-rule" in violation


def test_a_rules_bullet_with_text_instead_of_an_id_is_a_violation(
    tmp_path: Path,
) -> None:
    """Rule text in an ADR is a second copy that drifts from the standards."""
    root = _repo(tmp_path)
    _adr(root, body="## Rules\n\n- One package per dependency set.\n")

    assert _rules(adr_violations(root)) == ["adr-unknown-rule"]
