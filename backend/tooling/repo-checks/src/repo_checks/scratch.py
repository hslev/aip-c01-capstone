"""Scratch copies of the repo for running gates without touching the real tree.

A scratch repo holds the working tree (tracked plus untracked, unignored
files), so uncommitted edits are checked too. Tasks run with the outer mise and
venv context stripped, so the copy resolves its own config roots.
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

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

_TASK_TIMEOUT_SECONDS = 600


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
        """Copy ``files`` over the repo, keeping their repo-relative paths."""
        shutil.copytree(files, self.path, dirs_exist_ok=True, symlinks=True)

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
            for key, value in os.environ.items()
            if not key.startswith(("MISE_", "GIT_")) and key != "VIRTUAL_ENV"
        }
        env["MISE_TRUSTED_CONFIG_PATHS"] = str(self.path)
        env["MISE_YES"] = "1"
        return env


@contextmanager
def scratch_repo(*, committed: bool = False) -> Generator[ScratchRepo]:
    """Yield a scratch copy of the repo.

    With ``committed``, the copy is a git repo whose only commit holds it all.
    """
    with tempfile.TemporaryDirectory(prefix="scratch-repo-") as tmp:
        repo = ScratchRepo(Path(tmp) / "repo")
        _copy_working_tree(_repo_root(), repo.path)
        if committed:
            _commit_everything(repo.path)
        yield repo


def _repo_root() -> Path:
    out = subprocess.run(  # noqa: S603 -- fixed argv from this module, no shell (expires 2027-06-30)
        [_executable("git"), "rev-parse", "--show-toplevel"],
        cwd=Path(__file__).parent,
        capture_output=True,
        text=True,
        check=True,
    )
    return Path(out.stdout.strip())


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
    for relative in filter(None, listed.split("\0")):
        src = source / relative
        if not src.exists() and not src.is_symlink():
            continue  # deleted in the working tree but still in the index
        dst = target / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink():
            dst.symlink_to(src.readlink())
        else:
            shutil.copy2(src, dst)


def _commit_everything(path: Path) -> None:
    identity = [
        "-c",
        "user.name=scratch",
        "-c",
        "user.email=scratch@example.invalid",
        "-c",
        "commit.gpgsign=false",
    ]
    for command in (
        ["init", "-q", "-b", "main"],
        ["add", "-A"],
        [*identity, "commit", "-q", "--no-verify", "-m", "scratch"],
    ):
        _git(path, *command)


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
