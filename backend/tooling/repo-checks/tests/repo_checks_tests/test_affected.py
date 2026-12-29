"""`mise run --affected //...:check` selects a changed package and its dependents."""

import pytest

from repo_checks.scratch import scratch_repo

# Unmarked (so `check` runs it) but drives mise in a scratch repo: well past the
# 1 s unit budget.
pytestmark = pytest.mark.timeout(600)


def test_change_in_platform_selects_platform_and_both_context_cores() -> None:
    """Both cores depend on platform, so both are re-checked."""
    with scratch_repo(committed=True) as repo:
        changed = (
            repo.path / "backend/shared/platform/src/capstone_platform/__init__.py"
        )
        changed.write_text(changed.read_text() + "\n# touched\n")

        selected = repo.affected_tasks("//...:check")

    assert {
        "//backend/shared/platform:check",
        "//backend/claims-handling/core:check",
        "//backend/portfolio-analytics/core:check",
    } <= selected
    assert "//backend/shared/contracts:check" not in selected
    assert "//:check" not in selected


def test_change_in_one_context_core_leaves_the_other_context_alone() -> None:
    """Contexts are independent, so neither re-checks the other."""
    with scratch_repo(committed=True) as repo:
        changed = (
            repo.path / "backend/claims-handling/core/src/claims_handling/__init__.py"
        )
        changed.write_text(changed.read_text() + "\n# touched\n")

        selected = repo.affected_tasks("//...:check")

    assert "//backend/claims-handling/core:check" in selected
    assert "//backend/portfolio-analytics/core:check" not in selected
    assert "//backend/shared/platform:check" not in selected
    assert "//:check" not in selected


def test_change_in_any_package_runs_the_import_graph_gate() -> None:
    """import-linter checks one repo-wide graph, so any package change runs it."""
    with scratch_repo(committed=True) as repo:
        changed = (
            repo.path
            / "backend/portfolio-analytics/core/src/portfolio_analytics/__init__.py"
        )
        changed.write_text(changed.read_text() + "\n# touched\n")

        result = repo.run("--affected", "--affected-base", "HEAD", "//...:check")

    assert result.exit_code == 0, result.output
    assert "[//:lint-imports]" in result.output


def test_contracts_change_runs_the_generated_files_gate() -> None:
    """A PR touching only contracts must still prove its committed schemas match."""
    with scratch_repo(committed=True) as repo:
        changed = repo.path / "backend/shared/contracts/src/contracts/__init__.py"
        changed.write_text(changed.read_text() + "\n# touched\n")

        result = repo.run("--affected", "--affected-base", "HEAD", "//...:check")

    assert result.exit_code == 0, result.output
    assert "[//:gen-check]" in result.output


def test_a_change_to_the_personas_alone_checks_that_the_sweeper_names_them() -> None:
    """The file belongs to the web app, whose `check` is all that such a PR runs."""
    with scratch_repo(committed=True) as repo:
        changed = repo.path / "frontend/web/src/shared/persona/personas.json"
        changed.write_text(changed.read_text() + "\n")

        result = repo.run(
            "--dry-run", "--affected", "--affected-base", "HEAD", "//...:check"
        )

    assert result.exit_code == 0, result.output
    assert "[//:check-swept-personas]" in result.output


def test_root_only_change_selects_every_project_check() -> None:
    """A root file (shared config, docs) can break any gate, so every area re-runs."""
    with scratch_repo(committed=True) as repo:
        changed = repo.path / "CODING_STANDARDS.md"
        changed.write_text(changed.read_text() + "\n<!-- touched -->\n")

        selected = repo.affected_tasks("//...:check")

    assert {
        "//backend/shared/platform:check",
        "//frontend/web:check",
        "//frontend/api-client:check",
        "//infra:check",
    } <= selected
