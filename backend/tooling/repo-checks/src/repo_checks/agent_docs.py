"""Agent-docs guard: instruction files stay lean and every agent loads them.

Each level holds an ``AGENTS.md`` and a sibling ``CLAUDE.md`` symlink to it
(Claude Code reads only ``CLAUDE.md``). Rules:

- ``agent-docs-over-budget``: the root ``AGENTS.md`` is at most
  ``ROOT_MAX_LINES`` long, a nested one at most ``NESTED_MAX_LINES``.
- ``agent-docs-missing-claude-symlink``: an ``AGENTS.md`` has no ``CLAUDE.md``
  symlink beside it pointing at it.
- ``agent-docs-claude-not-symlink``: a ``CLAUDE.md`` is a regular file, so its
  content would diverge from ``AGENTS.md``.

Run as ``python -m repo_checks.agent_docs [PATH ...]``: with paths (prek's
staged files) only those files' folders are checked; without, the whole tree.
Each violation is one line ``<path>: <rule id>: <detail>``.
"""

import sys
from pathlib import Path

from repo_checks.repo import repo_root, source_files

# Thresholds from https://github.com/hslev/aip-c01-capstone/issues/38: every
# line costs context in every session, so the files hold only what an agent
# can't learn by looking (tree, `mise tasks ls`, configs, CODING_STANDARDS.md files).
ROOT_MAX_LINES = 60
NESTED_MAX_LINES = 30

_AGENTS = "AGENTS.md"
_CLAUDE = "CLAUDE.md"


def agent_doc_violations(root: Path, paths: list[Path] | None = None) -> list[str]:
    """Every rule broken by the agent docs under ``root`` (or only ``paths``)."""
    if paths is None:
        folders = {p.parent for p in source_files(root, _AGENTS, _CLAUDE)}
    else:
        folders = {(root / p).parent for p in paths if p.name in {_AGENTS, _CLAUDE}}
    return [
        f"{(folder / name).relative_to(root)}: {problem}"
        for folder in sorted(folders)
        for name, problem in _problems(root, folder)
    ]


def _problems(root: Path, folder: Path) -> list[tuple[str, str]]:
    agents, claude = folder / _AGENTS, folder / _CLAUDE
    problems: list[tuple[str, str]] = []
    if claude.exists() and not claude.is_symlink():
        problems.append(
            (_CLAUDE, f"agent-docs-claude-not-symlink: make it a symlink to {_AGENTS}")
        )
    if agents.is_file():
        if not (claude.is_symlink() and claude.readlink() == Path(_AGENTS)):
            problems.append(
                (
                    _AGENTS,
                    "agent-docs-missing-claude-symlink: add `ln -s AGENTS.md CLAUDE.md`"
                    " beside it",
                )
            )
        limit = ROOT_MAX_LINES if folder == root else NESTED_MAX_LINES
        lines = len(agents.read_text().splitlines())
        if lines > limit:
            problems.append(
                (
                    _AGENTS,
                    f"agent-docs-over-budget: {lines} lines, limit {limit}; point at"
                    " docs instead of repeating them",
                )
            )
    return problems


def main(argv: list[str]) -> int:
    """Report violations for ``argv`` paths (or the whole repo); 1 if any."""
    root = repo_root()
    # Resolve only the folder: resolving the file would follow a CLAUDE.md symlink.
    paths = [
        (Path.cwd().resolve() / arg).parent.resolve().relative_to(root) / Path(arg).name
        for arg in argv
    ] or None
    violations = agent_doc_violations(root, paths)
    for violation in violations:
        sys.stderr.write(violation + "\n")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


__all__ = ["NESTED_MAX_LINES", "ROOT_MAX_LINES", "agent_doc_violations", "main"]
