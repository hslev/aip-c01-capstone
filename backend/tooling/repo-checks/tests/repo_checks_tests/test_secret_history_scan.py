"""`//:scan-secrets:history` finds a secret anywhere in git history (#32, CI only).

Deleting a leaked secret in a later commit doesn't un-leak it, so the CI scan
reads every commit; and it must reuse `.betterleaks.toml`, because the planted
fixtures' fake secrets are in history too.
"""

import pytest

from repo_checks.repo import repo_root
from repo_checks.scratch import ScratchRepo, scratch_repo

# Drives mise, git and Betterleaks in a scratch repo: well past the 1 s unit budget.
pytestmark = pytest.mark.timeout(600)

# Reuse the planted fake token rather than writing a secret into this file,
# which the working-tree scan would (rightly) flag.
_LEAK = (
    repo_root()
    / "backend/tooling/repo-checks/planted/betterleaks-fake-secret/files"
    / "backend/shared/platform/src/capstone_platform/planted_settings.py"
)


def _commit(repo: ScratchRepo, message: str) -> None:
    for command in (
        ("git", "add", "-A"),
        (
            "git",
            "-c",
            "user.name=scratch",
            "-c",
            "user.email=scratch@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "--no-verify",
            "-m",
            message,
        ),
    ):
        result = repo.run_command(*command)
        assert result.exit_code == 0, result.output


def test_clean_history_passes_despite_the_planted_fixtures() -> None:
    """The planted fake secrets are committed, and only the config hides them."""
    with scratch_repo(committed=True) as repo:
        result = repo.run("scan-secrets:history")

    assert result.exit_code == 0, result.output


def test_a_secret_deleted_in_a_later_commit_still_fails() -> None:
    """A secret that was ever committed is leaked, even if HEAD no longer has it."""
    with scratch_repo(committed=True) as repo:
        leak = repo.path / "backend/claims-handling/core/src/claims_handling/leak.py"
        leak.write_text(_LEAK.read_text())
        _commit(repo, "leak")
        leak.unlink()
        _commit(repo, "remove the leak")

        result = repo.run("scan-secrets:history")

    assert result.exit_code != 0, result.output
    assert "github-pat" in result.output, result.output
