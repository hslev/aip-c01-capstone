"""Standards guard: every rule in a ``CODING_STANDARDS.md`` is citable by its ID.

A rule is a top-level bullet ``- **`slug-id`** · <rule>`` followed by indented
``- *Why:* ...`` and ``- *Enforced:* ...`` lines (root ``CODING_STANDARDS.md`` >
Rule format). Rules:

- ``standards-malformed-rule``: a bold top-level bullet has no kebab-case ID.
- ``standards-duplicate-id``: an ID is used twice, in any of the files.
- ``standards-missing-why`` / ``standards-missing-enforced``: a rule lacks the line.
- ``standards-unknown-fixture``: *Enforced* names a ``planted/<name>`` fixture
  that doesn't exist under ``backend/tooling/repo-checks/planted/``.

Run as ``python -m repo_checks.standards``; it always checks the whole tree,
because IDs must be unique across files. Each violation is one line
``<path>:<line>: <rule id>: <detail>``.
"""

import re
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

from repo_checks.repo import repo_root, source_files

if TYPE_CHECKING:
    from pathlib import Path

STANDARDS_FILE = "CODING_STANDARDS.md"
PLANTED_DIR = "backend/tooling/repo-checks/planted"

_RULE_START = "- **"
_RULE = re.compile(r"^- \*\*`([a-z0-9]+(?:-[a-z0-9]+)*)`\*\* · \S")
_WHY = re.compile(r"^\s+- \*Why:\* \S")
_ENFORCED = re.compile(r"^\s+- \*Enforced:\* (\S.*)$")
_FIXTURE = re.compile(r"`planted/([^`/]+)`")


@dataclass(frozen=True, slots=True, kw_only=True)
class StandardRule:
    """One rule as written: where it is, and what its *Enforced* line claims."""

    id: str
    path: str
    line: int
    has_why: bool
    enforced: str | None
    fixtures: tuple[str, ...]


def standard_rules(root: Path) -> dict[str, StandardRule]:
    """Every well-formed rule under ``root`` by ID (first one wins on duplicates)."""
    rules: dict[str, StandardRule] = {}
    for rule in _all_rules(root):
        rules.setdefault(rule.id, rule)
    return rules


def standards_violations(root: Path) -> list[str]:
    """Every rule-template violation in the standards files under ``root``."""
    violations: list[str] = []
    seen: dict[str, str] = {}
    for path in _standards_files(root):
        relative = path.relative_to(root).as_posix()
        violations += [
            f"{relative}:{number}: standards-malformed-rule: give it a kebab-case"
            " ID: - **`slug-id`** · <rule>"
            for number, line in _top_level_lines(path)
            if line.startswith(_RULE_START) and not _RULE.match(line)
        ]
        for rule in _rules_in(path, relative):
            where = f"{relative}:{rule.line}"
            if rule.id in seen:
                violations.append(
                    f"{where}: standards-duplicate-id: `{rule.id}` is already"
                    f" used at {seen[rule.id]}"
                )
            else:
                seen[rule.id] = where
            violations += _rule_problems(root, rule, where)
    return violations


def _rule_problems(root: Path, rule: StandardRule, where: str) -> list[str]:
    problems: list[str] = []
    if not rule.has_why:
        problems.append(
            f"{where}: standards-missing-why: rule `{rule.id}` has no *Why:* line"
        )
    if rule.enforced is None:
        problems.append(
            f"{where}: standards-missing-enforced: rule `{rule.id}` has no"
            " *Enforced:* line (a gate, or `review`)"
        )
    problems += [
        f"{where}: standards-unknown-fixture: rule `{rule.id}` names"
        f" `planted/{name}`, which does not exist under {PLANTED_DIR}/"
        for name in rule.fixtures
        if not (root / PLANTED_DIR / name).is_dir()
    ]
    return problems


def _standards_files(root: Path) -> list[Path]:
    return list(source_files(root, STANDARDS_FILE))


def _all_rules(root: Path) -> list[StandardRule]:
    return [
        rule
        for path in _standards_files(root)
        for rule in _rules_in(path, path.relative_to(root).as_posix())
    ]


def _top_level_lines(path: Path) -> list[tuple[int, str]]:
    """Numbered lines outside code fences."""
    lines: list[tuple[int, str]] = []
    fenced = False
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            lines.append((number, line))
    return lines


def _rules_in(path: Path, relative: str) -> list[StandardRule]:
    """Each rule bullet with the indented lines under it."""
    blocks: list[tuple[str, int, list[str]]] = []
    for number, line in _top_level_lines(path):
        match = _RULE.match(line)
        if match:
            blocks.append((match.group(1), number, []))
        elif blocks and line[:1].isspace():
            blocks[-1][2].append(line)
        elif line.strip() and blocks:
            blocks.append(("", 0, []))  # ends the open rule
    return [_rule(relative, *block) for block in blocks if block[0]]


def _rule(relative: str, rule_id: str, line: int, body: list[str]) -> StandardRule:
    enforced = next((m.group(1) for b in body if (m := _ENFORCED.match(b))), None)
    return StandardRule(
        id=rule_id,
        path=relative,
        line=line,
        has_why=any(_WHY.match(b) for b in body),
        enforced=enforced,
        fixtures=tuple(_FIXTURE.findall(enforced or "")),
    )


def main() -> int:
    """Report every violation in the repo; 1 if any."""
    violations = standards_violations(repo_root())
    for violation in violations:
        sys.stderr.write(violation + "\n")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = [
    "PLANTED_DIR",
    "STANDARDS_FILE",
    "StandardRule",
    "main",
    "standard_rules",
    "standards_violations",
]
