"""Onboarding-docs guard: README.md and DEVS.md stay true to the repo.

The root README.md (the front door) and DEVS.md (human onboarding, the pair of
AGENTS.md) are mostly pointers, so they rot when what they point at moves.
Rules:

- ``onboarding-docs-workflow-unlisted``: a ``.github/workflows`` file whose name
  DEVS.md never mentions.
- ``onboarding-docs-unknown-task``: a ``mise run <task>`` in either file whose
  task (or ``...`` pattern) matches no task in ``mise tasks ls --all``.
- ``onboarding-docs-broken-link``: a relative Markdown link, outside code
  blocks, to a path that doesn't exist.
- ``onboarding-docs-tree-missing-path``: an entry of README.md's file tree
  that doesn't exist.
- ``onboarding-docs-tree-unlisted-dir``: a top-level folder (not hidden, not
  ``node_modules`` or ``__pycache__``) missing from README.md's tree.

Run as ``python -m repo_checks.onboarding_docs``: always the whole tree, since a
workflow or task change breaks the docs without touching them. Each violation is
one line ``<path>: <rule id>: <detail>``.
"""

import fnmatch
import json
import re
import shlex
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from pathlib import Path

_DEVS = "DEVS.md"
_README = "README.md"
_WORKFLOWS = ".github/workflows"

# `mise run [flags] <task>` up to the end of the code span or line.
_MISE_RUN = re.compile(r"\bmise run[ \t]+([^`\n]+)")
# `mise run` flags that take a value; every other flag stands alone.
_VALUED_FLAGS = frozenset({"--affected-base", "-j", "--jobs"})
# Fenced code blocks, then inline `[text](target)` links outside them.
_FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
_CODE_SPAN = re.compile(r"`([^`\n]+)`")
_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_EXTERNAL = re.compile(r"^(#|[a-z][a-z0-9+.-]*:)")
# One tree entry: indent (4 columns a level), connector, name, then a comment.
_TREE_ENTRY = re.compile(r"^(?P<indent>(?:│   |    )*)[├└]── (?P<name>\S+)")
_INDENT = 4
# Top-level folders that are installs or caches, not part of the layout.
_NOT_LAYOUT = frozenset({"node_modules", "__pycache__"})


def onboarding_doc_violations(root: Path, task_names: frozenset[str]) -> list[str]:
    """Every rule broken by the root README.md and DEVS.md under ``root``.

    ``task_names`` holds every mise task as ``//<path>:<name>`` (``//:<name>``
    at the root), as ``mise tasks ls --all --json`` prints them.
    """
    devs = _read(root / _DEVS)
    violations = [
        f"{_DEVS}: onboarding-docs-workflow-unlisted: {_WORKFLOWS}/{workflow.name}"
        " is never mentioned; describe what triggers it and what it does"
        for workflow in sorted((root / _WORKFLOWS).glob("*.y*ml"))
        if workflow.name not in devs
    ]
    tree = _tree_paths(_read(root / _README))
    violations += [
        f"{_README}: onboarding-docs-tree-missing-path: {path} is in the tree"
        " but not in the repo"
        for path in tree
        if not (root / path).exists()
    ]
    violations += [
        f"{_README}: onboarding-docs-tree-unlisted-dir: {folder.name}/ is missing"
        " from the tree; add it with a one-line comment"
        for folder in sorted(root.iterdir())
        if folder.is_dir()
        and not folder.name.startswith(".")
        and folder.name not in _NOT_LAYOUT
        and f"{folder.name}/" not in tree
    ]
    for name in (_README, _DEVS):
        text = _read(root / name)
        violations += [
            f"{name}: onboarding-docs-broken-link: {target} does not exist"
            for target in _relative_links(text)
            if not (root / target.partition("#")[0]).exists()
        ]
        violations += [
            f"{name}: onboarding-docs-unknown-task: `mise run {task}` names no task;"
            " see `mise tasks ls --all`"
            for task in _mise_run_tasks(text)
            if not _resolves(task, task_names)
        ]
    return violations


def _code(text: str) -> str:
    """Only the code in ``text``: fenced blocks, then inline code spans."""
    fences = [match[0] for match in _FENCE.finditer(text)]
    spans = [match[1] for match in _CODE_SPAN.finditer(_FENCE.sub("", text))]
    return "\n".join([*fences, *spans])


def _mise_run_tasks(text: str) -> list[str]:
    """The task each ``mise run`` command in ``text``'s code names, in order.

    Prose ("lets mise run only ...") and ``<placeholder>`` words are skipped.
    """
    tasks: list[str] = []
    for match in _MISE_RUN.finditer(_code(text)):
        try:
            words = shlex.split(match.group(1))
        except ValueError:
            words = match.group(1).split()
        skip_value = False
        for word in words:
            if skip_value:
                skip_value = False
            elif word.startswith("-"):
                skip_value = word in _VALUED_FLAGS
            else:
                if not word.startswith("<"):
                    tasks.append(word)
                break
    return tasks


def _tree_paths(text: str) -> list[str]:
    """Repo-relative paths of every entry in ``text``'s fenced file trees.

    Folders keep their trailing ``/``, so ``docs/`` and ``docs/adr/`` both
    appear for a nested entry.
    """
    paths: list[str] = []
    for block in _FENCE.findall(text):
        parents: list[str] = []
        for line in block.splitlines():
            entry = _TREE_ENTRY.match(line)
            if entry is None:
                continue
            depth = len(entry["indent"]) // _INDENT
            del parents[depth:]
            path = "".join(parents) + entry["name"]
            paths.append(path)
            if path.endswith("/"):
                parents.append(entry["name"])
    return paths


def _relative_links(text: str) -> list[str]:
    """Link targets in ``text`` outside code blocks that point into the repo."""
    prose = _FENCE.sub("", text)
    return [target for target in _LINK.findall(prose) if not _EXTERNAL.match(target)]


def _resolves(task: str, task_names: frozenset[str]) -> bool:
    """Whether ``task`` (a name, ``//path:name`` or ``...`` pattern) matches one."""
    qualified = task if task.startswith("//") else f"//:{task}"
    if "..." not in qualified:
        return qualified in task_names
    pattern = qualified.replace("...", "*")
    return any(fnmatch.fnmatchcase(name, pattern) for name in task_names)


def _read(path: Path) -> str:
    return path.read_text() if path.is_file() else ""


def _mise_task_names(root: Path) -> frozenset[str]:
    """Every task mise knows in ``root``'s monorepo, hidden ones included."""
    mise = shutil.which("mise")
    if mise is None:
        msg = "mise is not on PATH; run this through `mise run check-onboarding-docs`"
        raise FileNotFoundError(msg)
    listed = subprocess.run(  # noqa: S603 -- fixed argv, no shell (expires 2027-06-30)
        [mise, "tasks", "ls", "--all", "--hidden", "--json"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return frozenset(task["name"] for task in json.loads(listed.stdout))


def main() -> int:
    """Report violations for the whole repo; 1 if any."""
    root = repo_root()
    violations = onboarding_doc_violations(root, _mise_task_names(root))
    for violation in violations:
        sys.stderr.write(violation + "\n")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["main", "onboarding_doc_violations"]
