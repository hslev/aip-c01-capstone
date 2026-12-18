"""The deployable zip check catches artefacts that only work on the build machine."""

import zipfile
from typing import TYPE_CHECKING

from repo_checks.deployable_zip import zip_problems

if TYPE_CHECKING:
    from pathlib import Path


def _zip(tmp_path: Path, files: dict[str, str]) -> Path:
    path = tmp_path / "pkg.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, body in files.items():
            zf.writestr(name, body)
    return path


def test_an_editable_pth_to_an_absolute_path_is_a_problem(tmp_path: Path) -> None:
    """An editable install points at the builder's checkout, which Lambda lacks."""
    path = _zip(tmp_path, {"__editable__.cost_guard.pth": "/Users/dev/repo/src\n"})

    assert zip_problems(path) == [
        "__editable__.cost_guard.pth points at an absolute path: /Users/dev/repo/src"
    ]


def test_uv_lock_file_in_the_zip_is_a_problem(tmp_path: Path) -> None:
    """The `.lock` uv leaves in the target dir is build-time state, not code."""
    path = _zip(tmp_path, {".lock": "", "cost_guard/__init__.py": ""})

    assert zip_problems(path) == [".lock is uv's lock file"]


def test_plain_packages_and_relative_pth_are_fine(tmp_path: Path) -> None:
    """Regular modules and a `.pth` naming a sibling directory pass."""
    path = _zip(tmp_path, {"cost_guard/__init__.py": "", "extra.pth": "vendored\n"})

    assert zip_problems(path) == []
