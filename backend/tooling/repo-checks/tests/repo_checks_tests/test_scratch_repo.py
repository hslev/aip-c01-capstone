"""Scratch copies hold the working tree, whatever else sits untracked in it.

Agents and people keep untracked clones and worktrees inside the checkout; the
planted-violation harness and the --affected tests must still be able to copy it.
"""

import os
from typing import TYPE_CHECKING

import pytest

from repo_checks.scratch import scratch_repo

if TYPE_CHECKING:
    from pathlib import Path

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


def test_a_git_lfs_file_is_an_empty_stand_in_in_the_copy() -> None:
    """The golden set's PDFs are 12 MB, and every planted fixture makes its own copy.

    No gate reads an LFS file's content, so the copy only keeps its path.
    """
    with scratch_repo(committed=True) as outer:
        (outer.path / ".gitattributes").write_text("*.big filter=lfs -text\n")
        (outer.path / "data.big").write_text("many megabytes\n")
        (outer.path / "data.small").write_text("a few bytes\n")

        with scratch_repo(source=outer.path) as copy:
            assert (copy.path / "data.big").read_text() == ""
            assert (copy.path / "data.small").read_text() == "a few bytes\n"


def test_a_scratch_run_does_not_see_the_outer_ci_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On GitHub, mise --affected and oxlint read the runner's variables.

    mise took the PR's merge commit from them as the head, which the scratch
    repo lacks; a scratch run must behave as it does on a laptop.
    """
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_SHA", "0" * 40)
    monkeypatch.setenv("RUNNER_OS", "Linux")
    monkeypatch.setenv("ACTIONS_RUNTIME_URL", "https://example.invalid/")
    with scratch_repo() as repo:
        seen = repo.run_command("env").output.splitlines()

    leaked = [
        line
        for line in seen
        if line.startswith(("CI=", "GITHUB_", "RUNNER_", "ACTIONS_"))
    ]
    assert leaked == []


_NESTED_PROBE = """\
import os
import time


def test_nested_run_is_one_process_without_the_unit_budget() -> None:
    assert "PYTEST_XDIST_WORKER" not in os.environ
    time.sleep(1.5)
"""


def test_a_nested_pytest_run_is_serial_and_has_no_unit_timeout() -> None:
    """The planted suite already runs one gate per xdist worker (#69).

    A nested pytest that fanned out again, under the 1 s unit budget, timed out
    on load instead of failing on its planted rule.
    """
    with scratch_repo() as repo:
        probe = repo.path / "backend/tooling/repo-checks/tests/test_nested_probe.py"
        probe.write_text(_NESTED_PROBE)
        result = repo.run_command(
            "uv", "run", "--frozen", "--all-packages", "pytest", str(probe)
        )

    assert result.exit_code == 0, result.output
    assert "1 passed" in result.output, result.output


def test_an_overlay_the_same_size_and_age_as_the_file_it_replaces_is_staged(
    tmp_path: Path,
) -> None:
    """In a fresh CI checkout every file shares one mtime.

    An overlay that kept its own mtime and matched the replaced file's size
    looked unchanged to git's stat cache, so a fixture's hook saw no files.
    Copy and commit within one second made the ctimes match too on CI; turning
    ctime off here stands in for that without depending on timing.
    """
    files = tmp_path / "files"
    with scratch_repo(committed=True) as repo:
        target = repo.path / "VERSION"
        planted = files / "VERSION"
        planted.parent.mkdir()
        planted.write_text("9" * (len(target.read_text()) - 1) + "\n")
        repo.run_command("git", "config", "core.trustctime", "false")
        stat = target.stat()
        os.utime(planted, ns=(stat.st_atime_ns, stat.st_mtime_ns))

        repo.overlay(files)

        assert repo.run_command("git", "status", "--porcelain").output.split() == [
            "M",
            "VERSION",
        ]
