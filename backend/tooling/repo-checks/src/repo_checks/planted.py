"""Planted-violation harness: prove each gate fails on a known-bad change.

A fixture is a directory under ``backend/tooling/repo-checks/planted/<name>/``:

- ``fixture.toml`` with ``task`` (the mise task to run, e.g.
  ``//backend/claims-handling/core:lint``), ``rule`` (text the failure output
  must contain, e.g. a Ruff code) and ``why`` (one line).
- ``files/``: files laid out at their repo-relative paths. They are copied over a
  scratch copy of the repo, so they may add new files or replace existing ones.

The harness copies the working tree (tracked plus untracked, unignored files)
into a temporary directory, overlays ``files/`` and runs ``mise run <task>``
there, so the real repo is never touched and fixtures can run in parallel.
"""

import os
import shutil
import subprocess
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

_PLANTED_DIR = Path(__file__).resolve().parents[2] / "planted"
_TASK_TIMEOUT_SECONDS = 600


@dataclass(frozen=True, slots=True)
class RunResult:
    """Exit code and combined stdout/stderr of one gate run."""

    exit_code: int
    output: str


@dataclass(frozen=True, slots=True)
class PlantedViolation:
    """One known-bad change and the gate that must reject it."""

    name: str
    why: str
    task: str
    rule: str
    files: Path

    def run(self) -> RunResult:
        """Run this fixture's gate against a scratch repo with the violation."""
        with tempfile.TemporaryDirectory(prefix=f"planted-{self.name}-") as tmp:
            scratch = Path(tmp) / "repo"
            _copy_working_tree(_repo_root(), scratch)
            shutil.copytree(self.files, scratch, dirs_exist_ok=True, symlinks=True)
            return _run_mise_task(scratch, self.task)


def all_planted_violations() -> list[PlantedViolation]:
    """Load every fixture under ``planted/``, sorted by name."""
    return [
        _load(fixture_dir)
        for fixture_dir in sorted(_PLANTED_DIR.iterdir())
        if fixture_dir.is_dir()
    ]


def _load(fixture_dir: Path) -> PlantedViolation:
    config = tomllib.loads((fixture_dir / "fixture.toml").read_text())
    return PlantedViolation(
        name=fixture_dir.name,
        why=config["why"],
        task=config["task"],
        rule=config["rule"],
        files=fixture_dir / "files",
    )


def _repo_root() -> Path:
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=_PLANTED_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    return Path(out.stdout.strip())


def _copy_working_tree(source: Path, target: Path) -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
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
            dst.symlink_to(os.readlink(src))
        else:
            shutil.copy2(src, dst)


def _run_mise_task(scratch: Path, task: str) -> RunResult:
    # Drop the outer mise/venv context so the scratch repo resolves its own
    # config roots and tools instead of inheriting the real repo's.
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("MISE_") and key != "VIRTUAL_ENV"
    }
    env["MISE_TRUSTED_CONFIG_PATHS"] = str(scratch)
    env["MISE_YES"] = "1"
    completed = subprocess.run(
        ["mise", "run", task],
        cwd=scratch,
        env=env,
        capture_output=True,
        text=True,
        timeout=_TASK_TIMEOUT_SECONDS,
        check=False,
    )
    return RunResult(completed.returncode, completed.stdout + completed.stderr)


__all__ = ["PlantedViolation", "RunResult", "all_planted_violations"]
