"""README.md and DEVS.md stay true to the repo they onboard people to."""

from typing import TYPE_CHECKING

from repo_checks.onboarding_docs import onboarding_doc_violations

if TYPE_CHECKING:
    from pathlib import Path

_TREE = "```text\n.\n├── docs/       ADRs\n└── DEVS.md     onboarding\n```\n"


def _repo(
    root: Path,
    *,
    devs: str = "Runs [ci.yml](.github/workflows/ci.yml).\n",
    readme: str = _TREE,
) -> Path:
    """A minimal repo whose README.md and DEVS.md agree with it."""
    (root / ".github/workflows").mkdir(parents=True)
    (root / ".github/workflows/ci.yml").write_text("name: ci\n")
    (root / "docs").mkdir()
    (root / "DEVS.md").write_text(devs)
    (root / "README.md").write_text(readme)
    return root


def _rules(violations: list[str]) -> list[str]:
    return [v.split(": ")[1] for v in violations]


def test_docs_that_match_the_repo_pass(tmp_path: Path) -> None:
    """The guard must not block docs that are in sync."""
    assert onboarding_doc_violations(_repo(tmp_path), frozenset()) == []


def test_a_workflow_devs_md_never_mentions_is_a_violation(tmp_path: Path) -> None:
    """A newcomer can't learn about a pipeline the onboarding doc leaves out."""
    root = _repo(tmp_path)
    (root / ".github/workflows/nightly.yml").write_text("name: nightly\n")

    violations = onboarding_doc_violations(root, frozenset())

    assert _rules(violations) == ["onboarding-docs-workflow-unlisted"]
    assert "nightly.yml" in violations[0]


_TASKS = frozenset({"//:check", "//:floci:up", "//infra:plan", "//backend/x/y:check"})


def test_mise_run_commands_naming_real_tasks_pass(tmp_path: Path) -> None:
    """Root names, `//path:task` names, `...` patterns and flags all resolve."""
    devs = (
        "Runs [ci.yml](.github/workflows/ci.yml).\n\n"
        "Run `mise run check`, then `mise run --affected //...:check`.\n\n"
        "```sh\nmise run floci:up\nMISE_ENV=dev mise run '//infra:plan'\n"
        "mise run --affected --affected-base origin/main //...:check\n```\n"
    )
    root = _repo(tmp_path, devs=devs)

    assert onboarding_doc_violations(root, _TASKS) == []


def test_prose_and_placeholders_are_not_commands(tmp_path: Path) -> None:
    """Only code is a command; `<task>` is a placeholder, not a task name."""
    devs = (
        "Runs [ci.yml](.github/workflows/ci.yml).\n\n"
        "That lets mise run only what changed; tasks are `mise run <task>`.\n"
        "The same `mise run` command works in a `dev-*` environment.\n"
    )

    assert onboarding_doc_violations(_repo(tmp_path, devs=devs), _TASKS) == []


def test_a_mise_run_naming_a_missing_task_is_a_violation(tmp_path: Path) -> None:
    """A setup step that fails on its first command loses the reader at once."""
    devs = "Runs [ci.yml](.github/workflows/ci.yml).\n\nRun `mise run //infra:aply`.\n"
    root = _repo(tmp_path, devs=devs)

    violations = onboarding_doc_violations(root, _TASKS)

    assert _rules(violations) == ["onboarding-docs-unknown-task"]
    assert "//infra:aply" in violations[0]


def test_links_to_files_folders_anchors_and_urls_pass(tmp_path: Path) -> None:
    """Only relative links are checked; an anchor after a path is ignored."""
    readme = (
        _TREE + "See [docs](docs/), [devs](./DEVS.md#setup), [top](#top),"
        " [web](https://example.com) and [mail](mailto:a@example.com).\n"
    )

    assert onboarding_doc_violations(_repo(tmp_path, readme=readme), _TASKS) == []


def test_a_relative_link_to_a_missing_file_is_a_violation(tmp_path: Path) -> None:
    """A renamed ADR or stack must not leave a dead link in the front door."""
    readme = _TREE + "Read [ADR 1](docs/adr/0001-gone.md).\n"

    violations = onboarding_doc_violations(_repo(tmp_path, readme=readme), _TASKS)

    assert _rules(violations) == ["onboarding-docs-broken-link"]
    assert "docs/adr/0001-gone.md" in violations[0]


def test_a_tree_path_that_does_not_exist_is_a_violation(tmp_path: Path) -> None:
    """A tree entry for a moved or deleted folder points readers nowhere."""
    readme = (
        "```text\n.\n├── docs/           ADRs\n│   └── adr/        one per decision\n"
        "└── DEVS.md         onboarding\n```\n"
    )

    violations = onboarding_doc_violations(_repo(tmp_path, readme=readme), _TASKS)

    assert _rules(violations) == ["onboarding-docs-tree-missing-path"]
    assert "docs/adr/" in violations[0]


def test_a_top_level_folder_missing_from_the_tree_is_a_violation(
    tmp_path: Path,
) -> None:
    """A new top-level folder must be explained where newcomers look first."""
    root = _repo(tmp_path)
    (root / "scripts").mkdir()
    # Hidden and installed folders are tooling noise, not part of the layout.
    (root / ".venv").mkdir()
    (root / "node_modules").mkdir()
    (root / "__pycache__").mkdir()

    violations = onboarding_doc_violations(root, _TASKS)

    assert _rules(violations) == ["onboarding-docs-tree-unlisted-dir"]
    assert "scripts/" in violations[0]


def test_links_inside_code_blocks_are_not_checked(tmp_path: Path) -> None:
    """A code sample is not a link a reader can follow."""
    devs = "Runs [ci.yml](.github/workflows/ci.yml).\n\n```md\n[x](nowhere.md)\n```\n"

    assert onboarding_doc_violations(_repo(tmp_path, devs=devs), _TASKS) == []
