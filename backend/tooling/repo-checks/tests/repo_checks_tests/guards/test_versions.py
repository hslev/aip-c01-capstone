"""Every package manifest carries the one repo version in the root VERSION file."""

import json
from typing import TYPE_CHECKING

from repo_checks.versions import version_violations

if TYPE_CHECKING:
    from pathlib import Path


def _repo(root: Path, version: str = "0.3.1\n") -> Path:
    """A minimal repo with one backend and one frontend package, all in sync."""
    (root / "VERSION").write_text(version)
    backend = root / "backend/shared/platform"
    backend.mkdir(parents=True)
    (backend / "pyproject.toml").write_text(
        '[project]\nname = "capstone-platform"\nversion = "0.3.1"\n'
    )
    frontend = root / "frontend/web"
    frontend.mkdir(parents=True)
    (frontend / "package.json").write_text(
        json.dumps({"name": "@capstone/web", "version": "0.3.1"})
    )
    return root


def _rules(violations: list[str]) -> list[str]:
    return [v.split(": ")[1] for v in violations]


def test_manifests_matching_version_pass(tmp_path: Path) -> None:
    """A gate that fails a correct repo gets bypassed.

    An editor's trailing newline or stray space in VERSION is not drift.
    """
    assert version_violations(_repo(tmp_path, "  0.3.1 \n")) == []


def test_a_pyproject_behind_version_is_a_violation(tmp_path: Path) -> None:
    """A package left at an old version would report the wrong release at runtime."""
    root = _repo(tmp_path)
    (root / "backend/shared/platform/pyproject.toml").write_text(
        '[project]\nname = "capstone-platform"\nversion = "0.0.0"\n'
    )

    violations = version_violations(root)

    assert _rules(violations) == ["versions-manifest-drift"]
    assert violations[0].startswith("backend/shared/platform/pyproject.toml")
    assert "0.0.0" in violations[0]


def test_a_package_json_without_a_version_is_a_violation(tmp_path: Path) -> None:
    """A new frontend package with no version field must not slip past the gate."""
    root = _repo(tmp_path)
    (root / "frontend/api-client").mkdir()
    (root / "frontend/api-client/package.json").write_text('{"name": "x"}')

    violations = version_violations(root)

    assert _rules(violations) == ["versions-manifest-drift"]
    assert violations[0].startswith("frontend/api-client/package.json")


def test_a_version_that_is_not_semver_is_a_violation(tmp_path: Path) -> None:
    """Tags, changelog headings and bump maths all assume plain x.y.z semver."""
    root = _repo(tmp_path, "v0.3.1\n")

    assert "versions-invalid-semver" in _rules(version_violations(root))


def test_a_missing_version_file_is_a_violation(tmp_path: Path) -> None:
    """Without the source of truth there is nothing to keep in sync."""
    root = _repo(tmp_path)
    (root / "VERSION").unlink()

    assert _rules(version_violations(root)) == ["versions-invalid-semver"]
