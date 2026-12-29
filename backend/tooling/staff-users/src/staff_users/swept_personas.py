"""Persona gate: the sweeper of test Claims names every Persona's test user.

The sweeper's list is written out by hand on purpose: a mistake elsewhere must not
delete a real Adjuster's Claims. The price is that a new Persona can be forgotten
there, and then its Claims pile up in ``dev``. Rule:

- ``personas-swept``: a Persona's username is missing from ``TEST_USERNAMES``, or that
  list isn't written out.

Tooling never imports a context, so the list is read from the source. Run as
``python -m staff_users.swept_personas <sweep_test_claims.py>``. Each violation is one
line ``<path>: <rule id>: <detail>``.
"""

import ast
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from staff_users.personas import persona_users

if TYPE_CHECKING:
    from collections.abc import Iterable


def unswept_personas(sweeper: str, usernames: Iterable[str]) -> list[str]:
    """What is wrong with ``TEST_USERNAMES`` in the sweeper's source."""
    swept = _test_usernames(ast.parse(sweeper))
    if swept is None:
        return ["TEST_USERNAMES isn't a tuple of written-out names"]
    return [
        f"{username} is missing from TEST_USERNAMES"
        for username in usernames
        if username not in swept
    ]


def _test_usernames(module: ast.Module) -> tuple[object, ...] | None:
    for statement in module.body:
        match statement:
            case ast.Assign(targets=[ast.Name(id="TEST_USERNAMES")], value=value):
                try:
                    names = ast.literal_eval(value)
                except ValueError:
                    return None
                return names if isinstance(names, tuple) else None
    return None


def main() -> int:
    """Check the sweeper's source file named on the command line."""
    file = Path(sys.argv[1])
    usernames = [user.username for user, _ in persona_users()]
    unswept = unswept_personas(file.read_text(), usernames)
    for detail in unswept:
        sys.stderr.write(f"{file}: personas-swept: {detail}\n")
    return 1 if unswept else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["main", "unswept_personas"]
