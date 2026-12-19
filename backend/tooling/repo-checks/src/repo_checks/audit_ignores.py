"""Advisories `//:audit` may skip for now, read from the root ``audit-ignores.toml``.

`//:audit` fails on any advisory (stricter than #32, see CODING_STANDARDS.md >
Security). An advisory that can't be fixed yet gets an entry with ``id``,
``tool`` (``uv`` or ``bun``), ``reason`` and ``expires``; the suppression guard
fails `check` on a malformed or expired entry. Run as
``python -m repo_checks.audit_ignores <tool>`` to print that tool's flags.
"""

import sys
import tomllib
from typing import TYPE_CHECKING

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from pathlib import Path

FILE_NAME = "audit-ignores.toml"


def ignore_flags(root: Path, tool: str) -> list[str]:
    """``--ignore=<id>`` for every entry listed for ``tool``."""
    path = root / FILE_NAME
    if not path.exists():
        return []
    entries = tomllib.loads(path.read_text()).get("ignore", [])
    return [f"--ignore={entry['id']}" for entry in entries if entry.get("tool") == tool]


def main(argv: list[str]) -> int:
    """Print the flags for the tool named in ``argv``, one per line."""
    (tool,) = argv
    sys.stdout.write("".join(f"{flag}\n" for flag in ignore_flags(repo_root(), tool)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

__all__ = ["FILE_NAME", "ignore_flags", "main"]
