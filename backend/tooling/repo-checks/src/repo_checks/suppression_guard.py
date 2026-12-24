"""Suppression-expiry guard: exceptions to a rule can't become permanent (#32).

Every suppression names its rule(s), gives a reason after ``--`` and an expiry
date; it stays valid through that date. One tail format for every tool::

    # noqa: S603 -- <reason> (expires YYYY-MM-DD)
    # ty: ignore[invalid-argument-type] -- <reason> (expires YYYY-MM-DD)
    # trivy:ignore:AWS-0089 -- <reason> (expires YYYY-MM-DD)
    // oxlint-disable-next-line react/no-danger -- <reason> (expires YYYY-MM-DD)

Covered:

- Python comments: ``noqa``, ``ruff: noqa``, ``ty: ignore``, ``type: ignore``.
- OpenTofu comments: ``trivy:ignore:<id>``.
- TypeScript/JS comments: ``oxlint-disable*`` / ``eslint-disable*``.
- Baseline files (``.trivyignore``, ``.gitleaksignore``, ...): banned outright,
  since suppressions are inline only.
- ``audit-ignores.toml``: advisories ``//:audit`` skips, each with ``id``,
  ``tool``, ``reason`` and ``expires``.
- Quarantined tests: an unconditional ``pytest.mark.skip``/``pytest.skip`` reason,
  or a ``// quarantine:`` comment right above a bun ``test.skip``/``.todo``, reads
  ``quarantine: <issue URL> -- <reason> (expires YYYY-MM-DD)``.

Each violation is one line ``<path>:<line>: <rule id>: <detail>``.
"""

import ast
import datetime as dt
import io
import re
import tokenize
import tomllib
from typing import TYPE_CHECKING

from repo_checks.audit_ignores import AUDIT_TOOLS, FILE_NAME
from repo_checks.repo import source_files

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

_PY_DIRECTIVE = re.compile(
    r"^\s*(?:(?:ruff:\s*)?noqa\b(?::\s*(?P<codes>[A-Z]+[0-9]+(?:[\s,]+[A-Z]+[0-9]+)*))?"
    r"|(?:ty|type):\s*ignore\b(?:\[(?P<rules>[^\]]+)\])?)"
)
_TRIVY_DIRECTIVE = re.compile(r"(?:#|//)\s*trivy:ignore:(?P<rules>[A-Za-z0-9-]*)")
_LINT_DIRECTIVE = re.compile(
    r"(?://|/\*)\s*(?:oxlint|eslint)-disable(?:-next-line|-line)?\b"
    r"(?P<rules>(?:\s+(?!--)[\w@/-]+,?)*)"
)
_TS_SKIP = re.compile(r"\b(?:test|it|describe)\.(?:skip|todo)\(")
_QUARANTINE = re.compile(r"quarantine:\s*(?P<issue>https://github\.com/\S+/issues/\d+)")
_REASON = re.compile(
    r"^\s*--\s*(?P<reason>.*?)\s*(?:\(expires (?P<date>[^)]*)\))?\s*(?:\*/)?\s*$"
)

_BASELINE_FILES = (
    ".trivyignore",
    ".trivyignore.yaml",
    ".gitleaksignore",
    ".betterleaksignore",
)
_AUDIT_IGNORES = FILE_NAME
_TOOL_NAMES = ", ".join(list(AUDIT_TOOLS)[:-1]) + f" or {list(AUDIT_TOOLS)[-1]}"

type _Problems = Iterator[tuple[int, str]]


def suppression_violations(root: Path, *, today: dt.date) -> list[str]:
    """Every malformed or expired suppression in the files under ``root``."""
    checks: tuple[tuple[tuple[str, ...], Callable[[Path, dt.date], _Problems]], ...] = (
        (("*.py",), _python_problems),
        (("*.tf", "*.tftest.hcl"), _trivy_problems),
        (("*.ts", "*.tsx", "*.cjs", "*.mjs"), _typescript_problems),
        (_BASELINE_FILES, _baseline_problems),
        ((_AUDIT_IGNORES,), _audit_problems),
    )
    return [
        f"{path.relative_to(root)}:{line}: {problem}"
        for patterns, check in checks
        for path in source_files(root, *patterns)
        for line, problem in check(path, today)
    ]


def _python_problems(path: Path, today: dt.date) -> _Problems:
    text = path.read_text()
    # Tokenizing and parsing every file takes most of a unit test's 1 s, so only
    # files that contain a directive's or a skip's own word get it.
    if "noqa" in text or "ignore" in text:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT:
                for problem in _python_comment_problems(token.string, today):
                    yield token.start[0], problem
    if "skip" in text:
        for line, reason in _python_skip_reasons(text):
            for problem in _quarantine_problems(reason, today):
                yield line, problem


def _python_comment_problems(comment: str, today: dt.date) -> Iterator[str]:
    # One comment may chain several directives, each after its own hash.
    for segment in comment.split("#")[1:]:
        directive = _PY_DIRECTIVE.match(segment)
        if directive is None:
            continue
        if not (directive["codes"] or directive["rules"]):
            yield "suppression-no-rule: name the suppressed rule(s)"
        yield from _tail_problems(segment[directive.end() :], today)


def _python_skip_reasons(text: str) -> Iterator[tuple[int, str]]:
    """``(line, reason)`` of each unconditional ``pytest.mark.skip``/``pytest.skip``."""
    # Parsing every file of the repo is most of this guard's time.
    if "skip" not in text:
        return
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Call) and ast.unparse(node.func) in {
            "pytest.mark.skip",
            "pytest.skip",
        }:
            values = [
                *node.args,
                *(k.value for k in node.keywords if k.arg == "reason"),
            ]
            reason = next(
                (
                    v.value
                    for v in values
                    if isinstance(v, ast.Constant) and isinstance(v.value, str)
                ),
                "",
            )
            yield node.lineno, reason


def _trivy_problems(path: Path, today: dt.date) -> _Problems:
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        if directive := _TRIVY_DIRECTIVE.search(line):
            if not directive["rules"]:
                yield (
                    number,
                    "suppression-no-rule: name the check id (trivy:ignore:<id>)",
                )
            for problem in _tail_problems(line[directive.end() :], today):
                yield number, problem


def _typescript_problems(path: Path, today: dt.date) -> _Problems:
    lines = path.read_text().splitlines()
    for index, line in enumerate(lines):
        number = index + 1
        if directive := _LINT_DIRECTIVE.search(line):
            if not directive["rules"].strip():
                yield number, "suppression-no-rule: name the disabled rule(s)"
            for problem in _tail_problems(line[directive.end() :], today):
                yield number, problem
        if _TS_SKIP.search(line):
            above = lines[index - 1] if index else ""
            reason = above.split("//", 1)[1] if "//" in above else ""
            for problem in _quarantine_problems(reason, today):
                yield number, problem


def _baseline_problems(path: Path, _today: dt.date) -> _Problems:
    yield (
        1,
        (
            f"suppression-baseline-file: {path.name} is a baseline; "
            "suppress inline with a rule, reason and expiry instead"
        ),
    )


def _audit_problems(path: Path, today: dt.date) -> _Problems:
    entries = tomllib.loads(path.read_text()).get("ignore", [])
    for number, entry in enumerate(entries, start=1):
        tool = AUDIT_TOOLS.get(str(entry.get("tool")))
        if not entry.get("id") or tool is None:
            yield (
                number,
                "suppression-no-rule: each ignore needs an `id` and a "
                f"`tool` ({_TOOL_NAMES})",
            )
        elif tool.needs_resources and not _has_policy_addresses(entry):
            yield (
                number,
                f"suppression-no-rule: an {entry['tool']} ignore needs `resources`, "
                "the policies' plan addresses",
            )
        if not str(entry.get("reason", "")).strip():
            yield number, "suppression-no-reason: add `reason`"
        expires = entry.get("expires")
        if not isinstance(expires, dt.date):
            yield number, "suppression-no-expiry: add `expires = YYYY-MM-DD`"
        elif expires < today:
            yield number, f"suppression-expired: expired on {expires}; fix or renew"


def _has_policy_addresses(entry: dict[str, object]) -> bool:
    resources = entry.get("resources")
    return (
        isinstance(resources, list)
        and bool(resources)
        and all(isinstance(r, str) and r for r in resources)
    )


def _quarantine_problems(reason: str, today: dt.date) -> Iterator[str]:
    quarantine = _QUARANTINE.search(reason)
    if quarantine is None:
        yield (
            "suppression-quarantine: a skipped test is a quarantine; reason must read "
            "`quarantine: <issue URL> -- <reason> (expires YYYY-MM-DD)`"
        )
        return
    yield from _tail_problems(reason[quarantine.end() :], today)


def _tail_problems(tail: str, today: dt.date) -> Iterator[str]:
    parsed = _REASON.match(tail)
    if parsed is None or not parsed["reason"]:
        yield "suppression-no-reason: add ` -- <reason> (expires YYYY-MM-DD)`"
        return
    if parsed["date"] is None:
        yield "suppression-no-expiry: add `(expires YYYY-MM-DD)`"
        return
    try:
        expires = dt.date.fromisoformat(parsed["date"])
    except ValueError:
        yield f"suppression-no-expiry: {parsed['date']!r} is not YYYY-MM-DD"
        return
    if expires < today:
        yield f"suppression-expired: expired on {expires}; fix the code or renew"


__all__ = ["suppression_violations"]
