"""Does a change need the bootstrap plan? (#61).

The plan and apply workflows run on every PR and every push to ``main`` (a
required check must always report), and skip the AWS job when this says no.
The one list of what the bootstrap plan builds or runs lives here.

Run as ``python -m repo_checks.bootstrap_paths BASE HEAD``: prints ``true`` or
``false`` for ``git diff --name-only BASE...HEAD``. A missing base (GitHub's
all-zero SHA, or a commit the clone lacks) prints ``true``: plan when unsure.
"""

import subprocess
import sys
from typing import TYPE_CHECKING

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from collections.abc import Iterable

# Folders whose every file counts.
_FOLDERS = (
    "infra/",
    "backend/tooling/cost-guard/",
    # cost-guard's zip bundles capstone-platform.
    "backend/shared/platform/",
    # The zip build and the IAM gate's ignore list.
    "backend/tooling/repo-checks/",
    ".github/actions/bootstrap-plan/",
    ".github/actions/bootstrap-changes/",
)
# Single files: the locked tools, dependencies and actions, the accepted
# findings, the workflows themselves.
_FILES = frozenset(
    {
        "pyproject.toml",
        "uv.lock",
        "mise.toml",
        "mise.ci.toml",
        "audit-ignores.toml",
        ".github/workflows/plan.yml",
        ".github/workflows/apply.yml",
        # The commits of the actions both workflows run.
        ".github/workflows/actions.lock",
    }
)


def touches_bootstrap(changed: Iterable[str]) -> bool:
    """True if any of the repo-relative paths in ``changed`` affects the plan."""
    return any(path in _FILES or path.startswith(_FOLDERS) for path in changed)


def main(argv: list[str]) -> int:
    """Print ``true`` or ``false`` for the diff between the two commits in ``argv``."""
    base, head = argv
    diff = subprocess.run(  # noqa: S603 -- fixed argv, no shell (expires 2027-12-31)
        ["git", "diff", "--name-only", f"{base}...{head}"],  # noqa: S607 -- git from PATH, as in CI (expires 2027-12-31)
        cwd=repo_root(),
        capture_output=True,
        text=True,
        check=False,
    )
    needed = diff.returncode != 0 or touches_bootstrap(diff.stdout.splitlines())
    sys.stdout.write(f"{str(needed).lower()}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

__all__ = ["main", "touches_bootstrap"]
