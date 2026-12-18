"""Suppression-expiry guard: exceptions to a rule can't become permanent (#32).

Every inline suppression has the form::

    # noqa: S603 -- <reason> (expires YYYY-MM-DD)
    # ty: ignore[invalid-argument-type] -- <reason> (expires YYYY-MM-DD)

It names its rule(s), gives a reason after ``--`` and an expiry date; it stays
valid through that date. Covered directives: ``noqa``, ``ruff: noqa``,
``ty: ignore`` and ``type: ignore`` in Python files. Trivy, audit ignores and
quarantined tests join later with their own comment syntax.

Each violation is one line ``<path>:<line>: <rule id>: <detail>``.
"""

import datetime as dt
import io
import re
import tokenize
from typing import TYPE_CHECKING

from repo_checks.repo import source_files

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

_DIRECTIVE = re.compile(
    r"^\s*(?:(?:ruff:\s*)?noqa\b(?::\s*(?P<codes>[A-Z]+[0-9]+(?:[\s,]+[A-Z]+[0-9]+)*))?"
    r"|(?:ty|type):\s*ignore\b(?:\[(?P<rules>[^\]]+)\])?)"
)
_REASON = re.compile(r"^\s*--\s*(?P<reason>.*?)\s*(?:\(expires (?P<date>[^)]*)\))?\s*$")


def suppression_violations(root: Path, *, today: dt.date) -> list[str]:
    """Every malformed or expired suppression in the Python files under ``root``."""
    return [
        f"{path.relative_to(root)}:{line}: {problem}"
        for path in source_files(root, "*.py")
        for line, comment in _comments(path)
        for problem in _problems(comment, today)
    ]


def _comments(path: Path) -> Iterator[tuple[int, str]]:
    tokens = tokenize.generate_tokens(io.StringIO(path.read_text()).readline)
    for token in tokens:
        if token.type == tokenize.COMMENT:
            yield token.start[0], token.string


def _problems(comment: str, today: dt.date) -> Iterator[str]:
    # One comment may chain several directives, each after its own hash.
    for segment in comment.split("#")[1:]:
        directive = _DIRECTIVE.match(segment)
        if directive is None:
            continue
        if not (directive["codes"] or directive["rules"]):
            yield "suppression-no-rule: name the suppressed rule(s)"
        yield from _tail_problems(segment[directive.end() :], today)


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
