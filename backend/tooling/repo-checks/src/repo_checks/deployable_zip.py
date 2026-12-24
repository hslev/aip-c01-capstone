"""Build a deployable package's Lambda zip and prove it imports on its own (#30).

Run from a package dir by the generic ``build`` task:
``python -m repo_checks.deployable_zip .`` writes ``dist/<package>.zip``. With
``--for-this-machine`` it writes ``dist/<package>-local.zip`` instead, for the build
machine's own processor: Floci runs a Lambda on that one, and CI's is x86.

The recipe, each step with its why:

1. ``uv export --frozen --no-dev --no-editable --package <pkg>``: only this
   package's dependency closure, workspace members as real (non-editable)
   installs, so no ``.pth`` points back at the checkout.
2. ``uv pip install --no-deps --only-binary :all: --target``, from the monorepo
   root (the export's member paths are root-relative): ``--no-deps`` because the
   export is already the full, locked closure; the Lambda platform and Python
   are forced, and third-party packages come as wheels only (``--only-binary``
   per name, since the workspace members are local source trees that must be
   built), so nothing native is compiled for the build machine. The members are
   rebuilt every time (``--refresh-package``): uv's cached wheel of a member
   only changes with its ``pyproject.toml``, not its source.
3. Zip deterministically (fixed timestamps, sorted), so an unchanged package
   gives the same ``source_code_hash`` and IaC sees no diff. uv's ``.lock``,
   bytecode caches and console scripts (``bin/``, whose shebang is the build
   machine's interpreter path, so a laptop zip would differ from CI's) are
   left out.
4. Smoke test: the same locked closure is installed again for the build
   machine's own platform, and ``python -I -S`` with only that directory on
   ``sys.path`` (as Lambda puts only the unzipped artefact on it) imports every
   handler the package declares under ``[project.entry-points."capstone.lambda"]``.
   The Lambda wheels themselves can't load here (compiled ones such as
   pydantic-core target Linux arm64), so this proves the closure is complete
   and self-contained; step 2 proves every dependency has a Lambda wheel.
"""

import argparse
import platform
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
_X86_PLATFORM = "x86_64-manylinux_2_28"
LAMBDA_PYTHON = "3.14"
ENTRY_POINT_GROUP = "capstone.lambda"
_UV_LOCK_FILE = ".lock"
_SCRIPTS_DIR = "bin"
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


def build(package_dir: Path, *, for_this_machine: bool = False) -> Path:
    """Build, check and smoke-test ``package_dir``'s zip; return its path.

    ``for_this_machine`` builds for a Lambda in this machine's Docker, not in AWS.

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
    zip_path = dist / (f"{name}-local.zip" if for_this_machine else f"{name}.zip")
    is_x86 = for_this_machine and platform.machine() == "x86_64"
    with tempfile.TemporaryDirectory() as tmp:
        requirements = Path(tmp) / "requirements.txt"
        _export_closure(name, requirements)
        target = Path(tmp) / "lambda"
        install_closure(
            requirements,
            target,
            "--python-platform",
            _X86_PLATFORM if is_x86 else LAMBDA_PLATFORM,
            "--python-version",
            LAMBDA_PYTHON,
            *_wheels_only(requirements),
        )
        write_zip(target, zip_path)
        if problems := zip_problems(zip_path):
            sys.exit(f"{zip_path}:\n  " + "\n  ".join(problems))
        host = Path(tmp) / "host"
        install_closure(requirements, host)
        _smoke_import(host, handlers)
    return zip_path


def _export_closure(name: str, requirements: Path) -> None:
    _run(
        "uv", "export", "--quiet", "--frozen", "--no-dev", "--no-editable",
        "--no-hashes", "--package", name, "--output-file", str(requirements),
        cwd=repo_root(),
    )  # fmt: skip


def install_closure(
    requirements: Path, target: Path, *target_flags: str, root: Path | None = None
) -> None:
    """Install the exported closure in ``requirements`` into ``target``.

    ``root`` is where the export's member paths start (the monorepo root).
    """
    root = root or repo_root()
    _run(
        "uv", "pip", "install", "--quiet", "--no-deps", "--no-installer-metadata",
        "--no-compile-bytecode", *target_flags, "--target", str(target),
        "--requirements", str(requirements), *_rebuild_members(requirements, root),
        cwd=root,
    )  # fmt: skip


def _rebuild_members(requirements: Path, root: Path) -> list[str]:
    # uv keys a local member's cached wheel on its pyproject.toml, so a source
    # edit alone would ship the old wheel (#63): rebuild every member.
    flags: list[str] = []
    for line in requirements.read_text().splitlines():
        if line.startswith("."):
            pyproject = tomllib.loads((root / line / "pyproject.toml").read_text())
            flags += ["--refresh-package", str(pyproject["project"]["name"])]
    return flags


def _wheels_only(requirements: Path) -> list[str]:
    # A third-party sdist would be compiled for the build machine, not Lambda;
    # ":all:" can't be used, as it would also refuse to build the members.
    flags: list[str] = []
    for line in requirements.read_text().splitlines():
        name, sep, _ = line.partition("==")
        if sep and not line.startswith((".", "#", " ")):
            flags += ["--only-binary", name]
    return flags


def write_zip(source: Path, zip_path: Path) -> None:
    """Zip the install dir ``source`` the same way on every build machine.

    Console scripts (``bin/``) are left out, and dropped from each ``RECORD``:
    their shebang is the builder's interpreter path, so they would make a
    laptop build and a CI build differ, and Lambda never runs them.
    """
    files = sorted(
        (p.relative_to(source), p)
        for p in source.rglob("*")
        if p.is_file() and p.name != _UV_LOCK_FILE and "__pycache__" not in p.parts
    )
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, path in files:
            if name.parts[0] == _SCRIPTS_DIR:
                continue
            info = zipfile.ZipInfo(name.as_posix(), _FIXED_TIME)
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            body = path.read_bytes()
            if name.name == "RECORD" and name.parent.name.endswith(".dist-info"):
                body = _without_scripts(body)
            zf.writestr(info, body)


def _without_scripts(record: bytes) -> bytes:
    prefix = f"{_SCRIPTS_DIR}/".encode()
    return b"".join(
        line for line in record.splitlines(keepends=True) if not line.startswith(prefix)
    )


def _smoke_import(target: Path, handlers: Iterable[str]) -> None:
    # -I: no PYTHONPATH, user site or cwd; -S: no site-packages (not even the venv).
    checks = "; ".join(
        f"assert callable(getattr(importlib.import_module({mod!r}), {attr!r}))"
        for mod, _, attr in (h.partition(":") for h in handlers)
    )
    code = f"import sys, importlib; sys.path[:0] = [{str(target)!r}]; {checks}"
    _run(sys.executable, "-I", "-S", "-c", code, cwd=target, env={})


def _run(*cmd: str, cwd: Path, env: dict[str, str] | None = None) -> None:
    result = subprocess.run(cmd, cwd=cwd, env=env, check=False)  # noqa: S603 -- fixed argv, no shell (expires 2027-12-31)
    if result.returncode != 0:
        sys.exit(f"build step failed ({result.returncode}): {cmd[0]} {cmd[1]}")


def main() -> None:
    """CLI: build the zip for the given package dir."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("package_dir", type=Path)
    parser.add_argument("--for-this-machine", action="store_true")
    args = parser.parse_args()
    zip_path = build(args.package_dir.resolve(), for_this_machine=args.for_this_machine)
    sys.stdout.write(f"built {zip_path} (isolated import ok)\n")


if __name__ == "__main__":
    main()
