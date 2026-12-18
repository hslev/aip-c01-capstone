"""Build a deployable package's Lambda zip and prove it imports on its own (#30).

Run from a package dir by the generic ``build`` task:
``python -m repo_checks.deployable_zip .`` writes ``dist/<package>.zip``.

The recipe, each step with its why:

1. ``uv export --frozen --no-dev --no-editable --package <pkg>``: only this
   package's dependency closure, workspace members as real (non-editable)
   installs, so no ``.pth`` points back at the checkout.
2. ``uv pip install --no-deps --target``, from the monorepo root (the export's
   member paths are root-relative): ``--no-deps`` because the export is already
   the full, locked closure; the Lambda platform and Python are forced.
3. Zip deterministically (fixed timestamps, sorted), so an unchanged package
   gives the same ``source_code_hash`` and IaC sees no diff. uv's ``.lock`` and
   bytecode caches are left out.
4. Smoke test: ``python -I -S`` with only the zip on ``sys.path`` imports every
   handler the package declares under ``[project.entry-points."capstone.lambda"]``.
   Extension modules can't load from a zip, so this also proves the closure is
   pure Python, which a non-native build machine needs anyway.
"""

import argparse
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from repo_checks.repo import repo_root

if TYPE_CHECKING:
    from collections.abc import Iterable

# Lambda python3.14 on arm64 (Amazon Linux 2023, glibc 2.34).
LAMBDA_PLATFORM = "aarch64-manylinux_2_28"
LAMBDA_PYTHON = "3.14"
ENTRY_POINT_GROUP = "capstone.lambda"
_UV_LOCK_FILE = ".lock"
_FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def zip_problems(zip_path: Path) -> list[str]:
    """Reasons ``zip_path`` would not work as a Lambda artefact (empty = fine)."""
    problems: list[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            if PurePosixPath(name).name == _UV_LOCK_FILE:
                problems.append(f"{name} is uv's lock file")
            elif name.endswith(".pth"):
                problems.extend(
                    f"{name} points at an absolute path: {line}"
                    for line in zf.read(name).decode().splitlines()
                    if line.startswith("/") or line[1:3] == ":\\"
                )
    return problems


def build(package_dir: Path) -> Path:
    """Build, check and smoke-test ``package_dir``'s zip; return its path.

    Raises:
        SystemExit: the package declares no handler, or a check fails.
    """
    project = tomllib.loads((package_dir / "pyproject.toml").read_text())["project"]
    name = str(project["name"])
    group = project.get("entry-points", {}).get(ENTRY_POINT_GROUP, {})
    handlers = [str(target) for target in group.values()]
    if not handlers:
        msg = (
            f'{name}: declare a handler in [project.entry-points."{ENTRY_POINT_GROUP}"]'
        )
        sys.exit(msg)

    dist = package_dir / "dist"
    dist.mkdir(exist_ok=True)
    zip_path = dist / f"{name}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "target"
        _install_closure(name, Path(tmp) / "requirements.txt", target)
        _write_zip(target, zip_path)

    if problems := zip_problems(zip_path):
        sys.exit(f"{zip_path}:\n  " + "\n  ".join(problems))
    _smoke_import(zip_path, handlers)
    return zip_path


def _install_closure(name: str, requirements: Path, target: Path) -> None:
    root = repo_root()
    _run(
        "uv", "export", "--quiet", "--frozen", "--no-dev", "--no-editable",
        "--no-hashes", "--package", name, "--output-file", str(requirements),
        cwd=root,
    )  # fmt: skip
    _run(
        "uv", "pip", "install", "--quiet", "--no-deps", "--no-installer-metadata",
        "--no-compile-bytecode", "--python-platform", LAMBDA_PLATFORM,
        "--python-version", LAMBDA_PYTHON, "--target", str(target),
        "--requirements", str(requirements),
        cwd=root,
    )  # fmt: skip


def _write_zip(source: Path, zip_path: Path) -> None:
    files = sorted(
        p
        for p in source.rglob("*")
        if p.is_file() and p.name != _UV_LOCK_FILE and "__pycache__" not in p.parts
    )
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            info = zipfile.ZipInfo(path.relative_to(source).as_posix(), _FIXED_TIME)
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, path.read_bytes())


def _smoke_import(zip_path: Path, handlers: Iterable[str]) -> None:
    # -I: no PYTHONPATH, user site or cwd; -S: no site-packages (not even the venv).
    checks = "; ".join(
        f"assert callable(getattr(importlib.import_module({mod!r}), {attr!r}))"
        for mod, _, attr in (h.partition(":") for h in handlers)
    )
    code = f"import sys, importlib; sys.path[:0] = [{str(zip_path)!r}]; {checks}"
    _run(sys.executable, "-I", "-S", "-c", code, cwd=zip_path.parent, env={})


def _run(*cmd: str, cwd: Path, env: dict[str, str] | None = None) -> None:
    result = subprocess.run(cmd, cwd=cwd, env=env, check=False)  # noqa: S603 -- fixed argv, no shell (expires 2027-12-31)
    if result.returncode != 0:
        sys.exit(f"build step failed ({result.returncode}): {cmd[0]} {cmd[1]}")


def main() -> None:
    """CLI: build the zip for the package dir given as the only argument."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("package_dir", type=Path)
    zip_path = build(parser.parse_args().package_dir.resolve())
    sys.stdout.write(f"built {zip_path} (isolated import ok)\n")


if __name__ == "__main__":
    main()
