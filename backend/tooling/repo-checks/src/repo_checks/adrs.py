"""ADR guard: every ADR has the header and sections its template requires.

ADRs are ``docs/adr/NNNN-<slug>.md`` (system-wide) and
``docs/contexts/<context>/adr/NNNN-<slug>.md`` (one context); the format is the
``domain-modeling`` skill's ``ADR-FORMAT.md``. Rules:

- ``adr-missing-header``: no ``---`` header, or a header field is missing.
- ``adr-name-mismatch``: ``name`` is not the filename without ``NNNN-``/``.md``.
- ``adr-bad-type`` / ``adr-bad-kind``: a value outside its list.
- ``adr-scope-unmatched``: a ``scope`` glob matches no path in the repo.
- ``adr-wrong-folder``: a ``type: context`` ADR outside a context's ``adr/``,
  or any other type outside ``docs/adr/``.
- ``adr-missing-section``: a section its ``kind`` requires is missing.
- ``adr-unknown-rule``: a ``## Rules`` bullet is not a rule ID that a
  ``CODING_STANDARDS.md`` defines.

Run as ``python -m repo_checks.adrs``; it checks the whole tree. Each violation
is one line ``<path>: <rule id>: <detail>``.
"""

import re
import sys
from typing import TYPE_CHECKING

from repo_checks.repo import repo_root
from repo_checks.standards import standard_rules

if TYPE_CHECKING:
    from pathlib import Path

TYPES = ("repo", "backend", "frontend", "infra", "context")
KINDS = ("choice", "rule", "shape")
REQUIRED_SECTIONS = {
    "choice": ("Considered Options", "Revisit when"),
    "rule": ("Rules",),
    "shape": ("Layout",),
}
_FIELDS = ("name", "description", "type", "kind", "scope")
_FILENAME = re.compile(r"^\d{4}-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
_RULE_BULLET = re.compile(r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`\s*$")
_SYSTEM_GLOB = "docs/adr/*.md"
_CONTEXT_GLOB = "docs/contexts/*/adr/*.md"


def adr_violations(root: Path) -> list[str]:
    """Every format violation in the ADRs under ``root``."""
    rule_ids = set(standard_rules(root))
    violations: list[str] = []
    for path, in_context in _adr_files(root):
        relative = path.relative_to(root).as_posix()
        violations += [
            f"{relative}: {problem}"
            for problem in _problems(root, path, rule_ids, in_context=in_context)
        ]
    return violations


def _adr_files(root: Path) -> list[tuple[Path, bool]]:
    system = [(p, False) for p in sorted(root.glob(_SYSTEM_GLOB))]
    context = [(p, True) for p in sorted(root.glob(_CONTEXT_GLOB))]
    return system + context


def _problems(
    root: Path, path: Path, rule_ids: set[str], *, in_context: bool
) -> list[str]:
    text = path.read_text()
    header, body = _split_header(text)
    missing = [field for field in _FIELDS if not header.get(field, "")]
    if missing:
        return [f"adr-missing-header: add a --- header with {', '.join(missing)}"]
    return [
        *_header_problems(root, path, header, in_context=in_context),
        *_section_problems(header["kind"], body),
        *_rule_problems(body, rule_ids),
    ]


def _header_problems(
    root: Path, path: Path, header: dict[str, str], *, in_context: bool
) -> list[str]:
    problems: list[str] = []
    match = _FILENAME.match(path.name)
    slug = match.group("slug") if match else path.stem
    if header["name"] != slug:
        problems.append(
            f"adr-name-mismatch: name `{header['name']}` must be the filename"
            f" slug `{slug}` (files are NNNN-<slug>.md)"
        )
    if header["type"] not in TYPES:
        problems.append(f"adr-bad-type: `{header['type']}` is not one of {TYPES}")
    if header["kind"] not in KINDS:
        problems.append(f"adr-bad-kind: `{header['kind']}` is not one of {KINDS}")
    problems += [
        f"adr-scope-unmatched: scope glob `{glob}` matches no path"
        for glob in _scope(header["scope"])
        if next(root.glob(glob), None) is None
    ]
    if (header["type"] == "context") != in_context:
        problems.append(
            "adr-wrong-folder: a `type: context` ADR lives in"
            " docs/contexts/<context>/adr/, every other type in docs/adr/"
        )
    return problems


def _section_problems(kind: str, body: str) -> list[str]:
    headings = set(re.findall(r"^## (.+?)\s*$", body, flags=re.MULTILINE))
    return [
        f"adr-missing-section: a `{kind}` ADR needs a `## {section}` section"
        for section in REQUIRED_SECTIONS.get(kind, ())
        if section not in headings
    ]


def _rule_problems(body: str, rule_ids: set[str]) -> list[str]:
    problems: list[str] = []
    for bullet in _rules_bullets(body):
        match = _RULE_BULLET.match(bullet)
        if match is None:
            problems.append(
                f"adr-unknown-rule: `{bullet}` is not a rule ID; list IDs from"
                " the CODING_STANDARDS.md files, one per bullet: - `rule-id`"
            )
        elif match.group(1) not in rule_ids:
            problems.append(
                f"adr-unknown-rule: `{match.group(1)}` is defined in no"
                " CODING_STANDARDS.md"
            )
    return problems


def _rules_bullets(body: str) -> list[str]:
    """Top-level bullets in the ``## Rules`` section."""
    bullets: list[str] = []
    in_rules = False
    for line in body.splitlines():
        if line.startswith("## "):
            in_rules = line.strip() == "## Rules"
        elif in_rules and line.startswith("- "):
            bullets.append(line.rstrip())
    return bullets


def _split_header(text: str) -> tuple[dict[str, str], str]:
    """The ``key: value`` header between leading ``---`` lines, and the rest."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return {}, text
    end = lines.index("---", 1)
    header = {
        key.strip(): value.strip()
        for key, sep, value in (line.partition(":") for line in lines[1:end])
        if sep
    }
    return header, "\n".join(lines[end + 1 :])


def _scope(value: str) -> list[str]:
    """Globs from a YAML flow list, ``[a/*, b/*]``."""
    inner = value.strip().removeprefix("[").removesuffix("]")
    return [glob.strip() for glob in inner.split(",") if glob.strip()]


def main() -> int:
    """Report every violation in the repo; 1 if any."""
    violations = adr_violations(repo_root())
    for violation in violations:
        sys.stderr.write(violation + "\n")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["KINDS", "REQUIRED_SECTIONS", "TYPES", "adr_violations", "main"]
