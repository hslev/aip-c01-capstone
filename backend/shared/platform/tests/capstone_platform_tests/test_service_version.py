"""Telemetry names the release that is running: OTel ``service.version`` (#75)."""

from importlib.metadata import PackageNotFoundError
from pathlib import Path

import pytest

from capstone_platform import service_version

# tests/capstone_platform_tests/ -> platform -> shared -> backend -> repo root
_VERSION_FILE = Path(__file__).resolve().parents[5] / "VERSION"


def test_a_workspace_package_reports_the_repo_version() -> None:
    """Spans must carry the release from VERSION, which every package copies."""
    assert service_version("capstone-platform") == _VERSION_FILE.read_text().strip()


def test_an_unknown_distribution_fails_loudly() -> None:
    """A typo in the package name must break the cold start, not emit a fake version."""
    with pytest.raises(PackageNotFoundError):
        service_version("no-such-capstone-package")
