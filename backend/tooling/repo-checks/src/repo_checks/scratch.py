"""Scratch copies of the repo for running gates without touching the real tree.

A scratch repo holds the working tree (tracked plus untracked, unignored
files), so uncommitted edits are checked too. A Git LFS file is copied as an
empty stand-in: no gate reads its content, and there is a copy per fixture. Tasks
run with the outer mise and venv context stripped, so the copy resolves its own
config roots.
"""

import json
import os
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

_TASK_TIMEOUT_SECONDS = 600
_IDENTITY = (
    "-c",
    "user.name=scratch",
    "-c",
    "user.email=scratch@example.invalid",
    "-c",
    "commit.gpgsign=false",
)


def _executable(name: str) -> str:
    """Absolute path of a tool on PATH (mise puts the pinned ones there)."""
    path = shutil.which(name)
    if path is None:
        msg = f"{name} is not on PATH; run inside the mise environment"
        raise FileNotFoundError(msg)
    return path


@dataclass(frozen=True, slots=True)
class RunResult:
    """Exit code and combined stdout/stderr of one mise run."""

    exit_code: int
    output: str


@dataclass(frozen=True, slots=True)
class ScratchRepo:
    """A throwaway copy of the repo."""

    path: Path

    def overlay(self, files: Path) -> None:
        """Copy ``files`` over the repo, keeping their repo-relative paths.

        Each copy gets a fresh mtime (``shutil.copy``, not ``copy2``): a
        fixture keeping its checkout mtime, with the same size as the file it
        overwrites in place, looks unchanged to git's stat cache on a fast CI
        runner, so its hook would see no staged files.
        """
        shutil.copytree(
            files,
            self.path,
            dirs_exist_ok=True,
            symlinks=True,
            copy_function=shutil.copy,
        )

    def run(self, *args: str, env: Mapping[str, str] | None = None) -> RunResult:
        """Run ``mise run <args>`` in the scratch repo, with ``env`` added."""
        return self.run_command("mise", "run", *args, env=env)

    def run_command(
        self,
        *command: str,
        stdin: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> RunResult:
        """Run any command in the scratch repo, outside the outer mise context."""
        completed = subprocess.run(  # noqa: S603 -- fixed argv from this module, no shell (expires 2027-06-30)
            command,
            input=stdin,
            cwd=self.path,
            env={**self._env(), **(env or {})},
            capture_output=True,
            text=True,
            timeout=_TASK_TIMEOUT_SECONDS,
            check=False,
        )
        return RunResult(completed.returncode, completed.stdout + completed.stderr)

    def commit(self, message: str) -> None:
        """Stage every change and commit it with a throwaway identity."""
        _git(self.path, "add", "-A")
        _git(self.path, *_IDENTITY, "commit", "-q", "--no-verify", "-m", message)

    def run_hook(self, hook: str) -> RunResult:
        """Stage every change and run one prek hook on the staged files."""
        _git(self.path, "add", "-A")
        return self.run_command("mise", "x", "--", "prek", "run", hook)

    def affected_tasks(self, pattern: str) -> set[str]:
        """Names of the tasks ``--affected`` selects against ``HEAD``."""
        # Flags must come before the task pattern; after it, mise forwards
        # them to the task as arguments.
        result = self.run(
            "--affected", "--affected-base", "HEAD", "--affected-json", pattern
        )
        if result.exit_code != 0:
            raise RuntimeError(result.output)
        selection = json.loads(result.output[result.output.index("{") :])
        return {task["name"] for task in selection["tasks"]}

    def _env(self) -> dict[str, str]:
        env = {
            key: value
            for key, value in _without_git_context().items()
            # PYTEST_: the outer worker's own (PYTEST_XDIST_WORKER, ...).
            if not key.startswith(("MISE_", "PYTEST_", *_CI_RUNNER_PREFIXES))
            and key not in {"VIRTUAL_ENV", "CI"}
        }
        env["MISE_TRUSTED_CONFIG_PATHS"] = str(self.path)
        env["MISE_YES"] = "1"
        env["PYTEST_ADDOPTS"] = _NESTED_PYTEST_ADDOPTS
        return env


# Scratch runs already run one per xdist worker of the outer suite. A nested
# pytest that fanned out again (N x N processes) under the 1 s unit budget timed
# out on load instead of failing on its planted rule (#69). The outer run still
# holds the real tree to that budget; tier markers keep their own timeouts.
_NESTED_PYTEST_ADDOPTS = "--numprocesses=0 --timeout=0"


# The GitHub runner's own variables: a scratch run behaves as on a laptop.
# mise --affected takes its head commit from GITHUB_SHA, which a scratch repo
# never has, and linters switch to their GitHub annotation output.
_CI_RUNNER_PREFIXES = ("GITHUB_", "RUNNER_", "ACTIONS_")


@contextmanager
def scratch_repo(
    *, committed: bool = False, source: Path | None = None
) -> Generator[ScratchRepo]:
    """Yield a scratch copy of the repo (or of the git work tree at ``source``).

    With ``committed``, the copy is a git repo whose only commit holds it all.
    """
    with tempfile.TemporaryDirectory(prefix="scratch-repo-") as tmp:
        repo = ScratchRepo(Path(tmp) / "repo")
        _copy_working_tree(source or repo_root(), repo.path)
        if committed:
            _git(repo.path, "init", "-q", "-b", "main")
            repo.commit("scratch")
        yield repo


def _copy_working_tree(source: Path, target: Path) -> None:
    listed = subprocess.run(  # noqa: S603 -- fixed argv from this module, no shell (expires 2027-06-30)
        [
            _executable("git"),
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
        ],
        cwd=source,
        capture_output=True,
        check=True,
    ).stdout.decode()
    lfs_files = _lfs_files(source, listed)
    for relative in filter(None, listed.split("\0")):
        src = source / relative
        if not src.exists() and not src.is_symlink():
            continue  # deleted in the working tree but still in the index
        if relative.endswith("/"):
            continue  # an untracked nested git repo: not part of this tree
        dst = target / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink():
            dst.symlink_to(src.readlink())
        elif relative in lfs_files:
            dst.touch()
        else:
            shutil.copy2(src, dst)


def _lfs_files(source: Path, listed: str) -> frozenset[str]:
    """Paths in the NUL-separated ``listed`` that ``.gitattributes`` puts in LFS."""
    fields = subprocess.run(  # noqa: S603 -- fixed argv from this module, no shell (expires 2027-06-30)
        [_executable("git"), "check-attr", "-z", "--stdin", "filter"],
        input=listed.encode(),
        cwd=source,
        capture_output=True,
        check=True,
    ).stdout.decode()
    # <path> NUL <attribute> NUL <value> NUL, repeated.
    parts = fields.split("\0")
    return frozenset(
        path
        for path, value in zip(parts[::3], parts[2::3], strict=False)
        if value == "lfs"
    )


def _git(path: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 -- fixed argv from this module, no shell (expires 2027-06-30)
        [_executable("git"), *args],
        cwd=path,
        env=_without_git_context(),
        check=True,
        capture_output=True,
    )


def _without_git_context() -> dict[str, str]:
    # A git hook exports GIT_DIR/GIT_INDEX_FILE, which would point the scratch
    # repo's git commands at the real repo.
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


__all__ = ["RunResult", "ScratchRepo", "scratch_repo"]
