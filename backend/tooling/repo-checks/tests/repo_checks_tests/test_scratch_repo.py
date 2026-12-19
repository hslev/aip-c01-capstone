"""Scratch copies hold the working tree, whatever else sits untracked in it.

Agents and people keep untracked clones and worktrees inside the checkout; the
planted-violation harness and the --affected tests must still be able to copy it.
"""

import pytest

from repo_checks.scratch import scratch_repo

# Copies the repo and runs git: well past the 1 s unit budget.
pytestmark = pytest.mark.timeout(600)


def test_an_untracked_nested_git_repo_is_left_out_of_the_copy() -> None:
    """A nested repo is someone else's tree; copying must skip it, not crash."""
    with scratch_repo(committed=True) as outer:
        nested = outer.path / "scratch-clone"
        nested.mkdir()
        (nested / "notes.txt").write_text("not part of this repo\n")
        assert outer.run_command("git", "init", "-q", str(nested)).exit_code == 0

        with scratch_repo(source=outer.path) as copy:
            assert (copy.path / "mise.toml").is_file()
            assert not (copy.path / "scratch-clone").exists()
