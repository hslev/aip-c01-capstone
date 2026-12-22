"""Versions-in-sync guard: one repo version, copied into every manifest (#75).

The root ``VERSION`` file is the source of truth (``mise run release`` writes
it); every ``backend/*/*/pyproject.toml`` and ``frontend/*/package.json``
copies it. Rules:

- ``versions-invalid-semver``: ``VERSION`` is missing or isn't plain
  ``MAJOR.MINOR.PATCH`` (no ``v``, no pre-release; whitespace is trimmed).
- ``versions-manifest-drift``: a manifest's version differs from ``VERSION``.
  A new package created at ``0.0.0`` fails on purpose until it's set to the
  current version.

The globs, not a list, pick the manifests, so a new package is covered the
day it exists. Run as ``python -m repo_checks.versions``: always the whole
tree. Each violation is one line ``<path>: <rule id>: <detail>``.
"""

import json
import re
import sys
import tomllib
from typing import TYPE_CHECKING

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from pathlib import Path

_VERSION = "VERSION"
_SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_PYPROJECTS = "backend/*/*/pyproject.toml"
_PACKAGE_JSONS = "frontend/*/package.json"


def version_violations(root: Path) -> list[str]:
    """Every manifest under ``root`` whose version isn't the one in ``VERSION``."""
    path = root / _VERSION
    version = path.read_text().strip() if path.is_file() else ""
    if not _SEMVER.match(version):
        return [
            f"{_VERSION}: versions-invalid-semver: {version or 'missing'!r} is not"
            " MAJOR.MINOR.PATCH; run `mise run release`"
        ]
    manifests = [
        *((p, _pyproject_version(p)) for p in sorted(root.glob(_PYPROJECTS))),
        *((p, _package_json_version(p)) for p in sorted(root.glob(_PACKAGE_JSONS))),
    ]
    return [
        f"{manifest.relative_to(root)}: versions-manifest-drift: version"
        f" {found or 'missing'!r}, but {_VERSION} says {version!r}; set it to"
        f" {version}"
        for manifest, found in manifests
        if found != version
    ]


def _pyproject_version(path: Path) -> str | None:
    project = tomllib.loads(path.read_text()).get("project", {})
    return _as_version(project.get("version"))


def _package_json_version(path: Path) -> str | None:
    return _as_version(json.loads(path.read_text()).get("version"))


def _as_version(value: object) -> str | None:
    """A manifest's version field; anything but a string counts as missing."""
    return value if isinstance(value, str) else None


def main() -> int:
    """Report violations for the whole repo; 1 if any."""
    violations = version_violations(repo_root())
    for violation in violations:
        sys.stderr.write(violation + "\n")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["main", "version_violations"]
