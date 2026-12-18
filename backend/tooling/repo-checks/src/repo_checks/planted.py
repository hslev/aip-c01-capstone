"""Planted-violation harness: prove each gate fails on a known-bad change.

A fixture is a directory under ``backend/tooling/repo-checks/planted/<name>/``:

- ``fixture.toml`` with ``task`` (the mise task to run, e.g.
  ``//backend/claims-handling/core:lint``), ``rule`` (text the failure output
  must contain, e.g. a Ruff code) and ``why`` (one line). Optional ``hook``:
  a prek hook id that must also reject the violation when it is staged.
  Optional ``[env]`` table: environment variables for the run (e.g. planted
  credentials).
- ``files/``: files laid out at their repo-relative paths. They are copied over a
  scratch copy of the repo, so they may add new files or replace existing ones.
"""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from repo_checks.scratch import RunResult, scratch_repo

_PLANTED_DIR = Path(__file__).resolve().parents[2] / "planted"


@dataclass(frozen=True, slots=True)
class PlantedViolation:
    """One known-bad change and the gate that must reject it."""

    name: str
    why: str
    task: str
    rule: str
    files: Path
    hook: str | None = None
    env: dict[str, str] = field(default_factory=dict)

    def run(self) -> RunResult:
        """Run this fixture's gate against a scratch repo with the violation."""
        with scratch_repo() as repo:
            repo.overlay(self.files)
            return repo.run(self.task, env=self.env)

    def run_hook(self) -> RunResult:
        """Stage this fixture's files in a scratch git repo and run its prek hook."""
        if self.hook is None:
            msg = f"fixture {self.name} names no hook"
            raise ValueError(msg)
        with scratch_repo(committed=True) as repo:
            repo.overlay(self.files)
            return repo.run_hook(self.hook)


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
        hook=config.get("hook"),
        env=config.get("env", {}),
    )


__all__ = ["PlantedViolation", "all_planted_violations"]
