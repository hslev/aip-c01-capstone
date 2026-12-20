"""Where the repo being checked lives, and which of its files are scanned.

The root is found from this file, not from git: the planted-violation harness
runs guards in a scratch copy that is not a git repo.
"""

import fnmatch
import os
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

# src/repo_checks/repo.py -> repo-checks -> tooling -> backend -> root
_ROOT = Path(__file__).resolve().parents[5]

# Never scanned: hidden folders (venvs, caches, .git, agent worktrees),
# installed JS deps, and the planted-violation fixtures, broken on purpose.
_SKIPPED_DIRS = frozenset({"node_modules", "planted"})


def repo_root() -> Path:
    """The root of the repo this package was installed from."""
    return _ROOT


def source_files(root: Path, *patterns: str) -> Iterator[Path]:
    """Files under ``root`` whose name matches any of ``patterns``, sorted."""
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = sorted(
            d for d in subdirs if not d.startswith(".") and d not in _SKIPPED_DIRS
        )
        for name in sorted(files):
            if any(fnmatch.fnmatch(name, pattern) for pattern in patterns):
                yield Path(directory) / name


__all__ = ["repo_root", "source_files"]
