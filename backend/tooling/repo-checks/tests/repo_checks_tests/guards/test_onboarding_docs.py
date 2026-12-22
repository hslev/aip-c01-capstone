"""README.md and DEVS.md stay true to the repo they onboard people to."""

from typing import TYPE_CHECKING

from repo_checks.onboarding_docs import onboarding_doc_violations

if TYPE_CHECKING:
    from pathlib import Path

_TREE = "```text\n.\n├── docs/       ADRs\n└── DEVS.md     onboarding\n```\n"
_CI = "Runs [ci.yml](.github/workflows/ci.yml).\n\n"
_TASKS = frozenset({"//:check", "//:floci:up", "//infra:plan", "//backend/x/y:check"})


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


def test_mise_run_commands_naming_real_tasks_pass(tmp_path: Path) -> None:
    """Every way DEVS.md writes a real command must pass, or the gate gets ignored."""
    devs = (
        "Runs [ci.yml](.github/workflows/ci.yml).\n\n"
        "Run `mise run check`, then `mise run --affected //...:check`.\n\n"
        "```sh\nmise run floci:up\nMISE_ENV=dev mise run '//infra:plan'\n"
        "mise run --affected --affected-base origin/main //...:check\n```\n"
    )
    root = _repo(tmp_path, devs=devs)

    assert onboarding_doc_violations(root, _TASKS) == []


def test_prose_and_placeholders_are_not_commands(tmp_path: Path) -> None:
    """Prose and `<task>` placeholders aren't commands; flagging them is noise."""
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
    """Links a reader can follow must pass; only repo paths can go stale here."""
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


def test_flags_with_values_continuations_and_chains_resolve(tmp_path: Path) -> None:
    """A flag's value or a line break isn't a task; every task in a chain is."""
    devs = _CI + (
        "```sh\nmise run -C infra -o prefix check\nmise run \\\n  check\n```\n"
        "Then `mise run check ::: //infra:aply`.\n"
    )

    violations = onboarding_doc_violations(_repo(tmp_path, devs=devs), _TASKS)

    assert _rules(violations) == ["onboarding-docs-unknown-task"]
    assert "//infra:aply" in violations[0]


def test_a_workflow_named_only_inside_another_name_is_unlisted(
    tmp_path: Path,
) -> None:
    """Mentioning `weekly-ci.yml` must not count as describing `ci.yml`."""
    devs = "Runs [weekly-ci.yml](.github/workflows/weekly-ci.yml).\n"
    root = _repo(tmp_path, devs=devs)
    (root / ".github/workflows/weekly-ci.yml").write_text("name: weekly\n")

    violations = onboarding_doc_violations(root, _TASKS)

    assert _rules(violations) == ["onboarding-docs-workflow-unlisted"]
    assert "/ci.yml" in violations[0]


def test_root_absolute_links_and_links_with_titles_are_checked(
    tmp_path: Path,
) -> None:
    """GitHub resolves `/docs/...` from the repo root, and a title hides no link."""
    readme = _TREE + '[a](/docs/) and [b](docs/gone.md "Gone").\n'

    violations = onboarding_doc_violations(_repo(tmp_path, readme=readme), _TASKS)

    assert _rules(violations) == ["onboarding-docs-broken-link"]
    assert "docs/gone.md" in violations[0]


def test_code_in_spans_and_indented_fences_is_not_a_link(tmp_path: Path) -> None:
    """Link syntax shown as code, even inside a list item, is not a link."""
    devs = (
        _CI
        + "Write `[x](nowhere.md)`.\n\n1. Step:\n\n   ```md\n   [y](gone.md)\n   ```\n"
    )

    assert onboarding_doc_violations(_repo(tmp_path, devs=devs), _TASKS) == []


def test_a_gitignored_top_level_folder_needs_no_tree_entry(tmp_path: Path) -> None:
    """Build output like `htmlcov/` exists only locally, so it must not fail check."""
    root = _repo(tmp_path)
    (root / "htmlcov").mkdir()

    violations = onboarding_doc_violations(
        root, _TASKS, ignored_dirs=frozenset({"htmlcov"})
    )

    assert violations == []
