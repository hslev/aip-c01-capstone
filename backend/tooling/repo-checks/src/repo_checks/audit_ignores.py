"""Findings the security gates may skip for now, from the root ``audit-ignores.toml``.

`//:audit` fails on any advisory (stricter than #32, see CODING_STANDARDS.md
`gate-thresholds`). An advisory that can't be fixed yet gets an entry with ``id``,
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
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any, Final

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

FILE_NAME = "audit-ignores.toml"


@dataclass(frozen=True, kw_only=True)
class AuditTool:
    """What a tool's entries must carry, and how the tool is handed them."""

    # Entries name the exact plan addresses they cover (``resources``).
    needs_resources: bool = False
    # Text ``main`` prints for the tool, from the repo root.
    render: Callable[[Path], str]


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


def _flag_lines(root: Path, tool: str) -> str:
    return "".join(f"{flag}\n" for flag in ignore_flags(root, tool))


def _iam_validator_json(root: Path) -> str:
    return json.dumps(iam_validator_ignores(root)) + "\n"


# Every tool an entry may name: the guard accepts these and no others.
AUDIT_TOOLS: Final[dict[str, AuditTool]] = {
    "uv": AuditTool(render=partial(_flag_lines, tool="uv")),
    "bun": AuditTool(render=partial(_flag_lines, tool="bun")),
    "iam-validator": AuditTool(needs_resources=True, render=_iam_validator_json),
}


def _entries(root: Path) -> list[dict[str, Any]]:
    path = root / FILE_NAME
    if not path.exists():
        return []
    entries: list[dict[str, Any]] = tomllib.loads(path.read_text()).get("ignore", [])
    return entries


def main(argv: list[str]) -> int:
    """Print the ignores for the tool named in ``argv``."""
    (tool,) = argv
    sys.stdout.write(AUDIT_TOOLS[tool].render(repo_root()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

__all__ = [
    "AUDIT_TOOLS",
    "FILE_NAME",
    "AuditTool",
    "iam_validator_ignores",
    "ignore_flags",
    "main",
]
