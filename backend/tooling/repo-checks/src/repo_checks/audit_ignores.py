"""Findings the security gates may skip for now, from the root ``audit-ignores.toml``.

`//:audit` fails on any advisory (stricter than #32, see CODING_STANDARDS.md >
Security). An advisory that can't be fixed yet gets an entry with ``id``,
``tool`` (``uv`` or ``bun``), ``reason`` and ``expires``. An accepted IAM policy
validator finding (#61) has ``tool = "iam-validator"``, the finding code as
``id`` and the policies' plan addresses as ``resources``. The suppression guard
fails `check` on a malformed or expired entry. Run as
``python -m repo_checks.audit_ignores <tool>``: uv and bun get their flags, one
per line; iam-validator gets a JSON list of ``{code, policyName}``.
"""

import json
import sys
import tomllib
from typing import TYPE_CHECKING, Any

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from pathlib import Path

FILE_NAME = "audit-ignores.toml"


def ignore_flags(root: Path, tool: str) -> list[str]:
    """``--ignore=<id>`` for every entry listed for ``tool``."""
    return [
        f"--ignore={entry['id']}"
        for entry in _entries(root)
        if entry.get("tool") == tool
    ]


def iam_validator_ignores(root: Path) -> list[dict[str, str]]:
    """One ``{code, policyName}`` per listed policy of each iam-validator entry.

    Exact plan addresses, because the validator's own ``--ignore-finding``
    matches a bare resource name (``function``) that every module instance shares.
    """
    return [
        {"code": str(entry["id"]), "policyName": str(address)}
        for entry in _entries(root)
        if entry.get("tool") == "iam-validator"
        for address in entry.get("resources", [])
    ]


def _entries(root: Path) -> list[dict[str, Any]]:
    path = root / FILE_NAME
    if not path.exists():
        return []
    entries: list[dict[str, Any]] = tomllib.loads(path.read_text()).get("ignore", [])
    return entries


def main(argv: list[str]) -> int:
    """Print the ignores for the tool named in ``argv``."""
    (tool,) = argv
    if tool == "iam-validator":
        sys.stdout.write(json.dumps(iam_validator_ignores(repo_root())) + "\n")
        return 0
    sys.stdout.write("".join(f"{flag}\n" for flag in ignore_flags(repo_root(), tool)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

__all__ = ["FILE_NAME", "iam_validator_ignores", "ignore_flags", "main"]
