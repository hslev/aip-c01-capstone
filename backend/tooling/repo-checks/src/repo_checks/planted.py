"""Planted-violation harness: prove each gate fails on a known-bad change.

A fixture is a directory under ``backend/tooling/repo-checks/planted/<name>/``:

- ``fixture.toml`` with ``task`` (the mise task to run, e.g.
  ``//backend/claims-handling/core:lint``), ``rule`` (text the failure output
  must contain, e.g. a Ruff code) and ``why`` (one line). Optional ``hook``:
  a prek hook id that must also reject the violation when it is staged.
  ``tier = "integration"`` marks a gate that needs Docker, so it runs with that
  tier instead of with ``check``.
  Optional ``[env]`` table: environment variables for the run (e.g. planted
  credentials).
- ``files/``: files laid out at their repo-relative paths. They are copied over a
  scratch copy of the repo, so they may add new files or replace existing ones.
- ``base/`` (optional): the files as they were before the change, for a gate that
  compares with an earlier commit. They are committed before ``files/`` goes on top,
  so ``HEAD`` is the commit to compare with.
"""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from repo_checks.scratch import RunResult, scratch_repo

if TYPE_CHECKING:
    from collections.abc import Mapping

_PLANTED_DIR = Path(__file__).resolve().parents[2] / "planted"


@dataclass(frozen=True, slots=True)
class PlantedViolation:
    """One known-bad change and the gate that must reject it."""

    name: str
    why: str
    task: str
    rule: str
    files: Path
    base: Path | None = None
    hook: str | None = None
    tier: str | None = None
    env: dict[str, str] = field(default_factory=dict)

    def run(self, *, env: Mapping[str, str] | None = None) -> RunResult:
        """Run this fixture's gate against a scratch repo with the violation.

        ``env`` adds variables on top of the fixture's own.
        """
        with scratch_repo(committed=self.base is not None) as repo:
            if self.base is not None:
                repo.overlay(self.base)
                repo.commit("base")
            repo.overlay(self.files)
            return repo.run(self.task, env={**self.env, **(env or {})})

    def run_hook(self) -> RunResult:
        """Stage this fixture's files in a scratch git repo and run its prek hook."""
        if self.hook is None:
            msg = f"fixture {self.name} names no hook"
            raise ValueError(msg)
        with scratch_repo(committed=True) as repo:
            repo.overlay(self.files)
            return repo.run_hook(self.hook)


def all_planted_violations(*, tier: str | None = None) -> list[PlantedViolation]:
    """Load every fixture of ``tier`` (default: those ``check`` runs), by name."""
    fixtures = [
        _load(fixture_dir)
        for fixture_dir in sorted(_PLANTED_DIR.iterdir())
        if fixture_dir.is_dir()
    ]
    return [fixture for fixture in fixtures if fixture.tier == tier]


def _load(fixture_dir: Path) -> PlantedViolation:
    config = tomllib.loads((fixture_dir / "fixture.toml").read_text())
    base = fixture_dir / "base"
    return PlantedViolation(
        name=fixture_dir.name,
        why=config["why"],
        task=config["task"],
        rule=config["rule"],
        files=fixture_dir / "files",
        base=base if base.is_dir() else None,
        hook=config.get("hook"),
        tier=config.get("tier"),
        env=config.get("env", {}),
    )


__all__ = ["PlantedViolation", "all_planted_violations"]
