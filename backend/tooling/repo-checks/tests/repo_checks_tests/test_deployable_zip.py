"""The deployable zip check catches artefacts that only work on the build machine."""

import zipfile
from typing import TYPE_CHECKING

import pytest

from repo_checks.deployable_zip import install_closure, zip_problems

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


def _member(root: Path) -> Path:
    """A one-module workspace member; returns its module file."""
    src = root / "member" / "src" / "zipmember"
    src.mkdir(parents=True)
    (root / "member" / "pyproject.toml").write_text(
        '[project]\nname = "zipmember"\nversion = "0.1.0"\n'
        '[build-system]\nrequires = ["uv_build>=0.13,<0.15"]\n'
        'build-backend = "uv_build"\n'
    )
    return src / "__init__.py"


# Two real `uv pip install` builds: a cold uv cache first downloads uv_build,
# so the unit budget doesn't fit; the subprocess-heavy tests' budget instead.
@pytest.mark.timeout(600)
def test_a_source_edit_reaches_the_next_build(tmp_path: Path) -> None:
    """The build rebuilds a local member's wheel: uv keys it on pyproject.toml (#63).

    The stale wheel deployed pre-#63 code onto #63's narrower IAM rights.
    """
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("./member\n")
    module = _member(tmp_path)
    module.write_text("VERSION = 1\n")
    install_closure(requirements, tmp_path / "first", root=tmp_path)

    # Only the source changes, as in a normal code edit.
    module.write_text("VERSION = 2\n")
    install_closure(requirements, tmp_path / "second", root=tmp_path)

    assert (tmp_path / "second" / "zipmember" / "__init__.py").read_text() == (
        "VERSION = 2\n"
    )
