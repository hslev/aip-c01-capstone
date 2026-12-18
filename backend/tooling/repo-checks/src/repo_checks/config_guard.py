"""Config guard: the Ruff and ty config can't be relaxed quietly (#31, #38).

The agreed config lives only in the root ``ruff.toml`` and ``ty.toml``. Each
violation is one line starting with a stable rule id, e.g.
``ruff-select-missing: ...``, so a failing run names what was weakened.
"""

import tomllib
from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING, Any

from repo_checks.repo import source_files

if TYPE_CHECKING:
    from pathlib import Path

# The agreed stable select (#31) plus mccabe for C901 (#38). Stricter is fine;
# dropping any of these is not.
AGREED_RUFF_SELECT = frozenset(
    [
        "E",
        "W",
        "F",
        "I",
        "N",
        "UP",
        "B",
        "A",
        "C4",
        "C90",
        "DTZ",
        "T20",
        "PT",
        "RET",
        "SIM",
        "TID",
        "TC",
        "ARG",
        "PTH",
        "ERA",
        "PL",
        "RUF",
        "ASYNC",
        "S",
        "BLE",
        "TRY",
        "EM",
        "G",
        "FBT",
        "PERF",
        "D",
        "ANN",
        "PGH",
    ]
)

# The only per-file ignore: asserts are how pytest tests check things.
AGREED_PER_FILE_IGNORES: Mapping[str, list[str]] = {"backend/*/*/tests/**": ["S101"]}

AGREED_LINE_LENGTH = 88

# TID251 bans (#31, #33); each key must stay banned.
AGREED_BANNED_APIS = frozenset(
    {
        "anyio",
        "unittest.mock",
        "aws_lambda_powertools.Tracer",
        "aws_lambda_powertools.tracing",
        "aws_xray_sdk",
    }
)

_RELAXING_LINT_KEYS = ("ignore", "extend-ignore", "extend-per-file-ignores")
# Complexity limits start at Ruff's defaults (#38); setting them is how they'd rise.
_THRESHOLD_SECTIONS = ("mccabe", "pylint")
_OTHER_CONFIG_NAMES = ("ruff.toml", ".ruff.toml", "ty.toml")

type Config = Mapping[str, Any]


def config_violations(root: Path) -> list[str]:
    """Every way the Ruff or ty config under ``root`` falls short of the standard."""
    ruff = _load(root / "ruff.toml")
    ty = _load(root / "ty.toml")
    return [
        *_ruff_violations(ruff),
        *_ty_violations(ty),
        *_shadowing_configs(root),
    ]


def _ruff_violations(ruff: Config) -> Iterator[str]:
    lint: Config = ruff.get("lint", {})
    if (
        ruff.get("preview")
        or lint.get("preview")
        or ruff.get("format", {}).get("preview")
    ):
        yield "ruff-preview: preview must stay off; preview rules change on upgrade"
    selected = {*lint.get("select", []), *lint.get("extend-select", [])}
    if "ALL" in selected:
        yield "ruff-select-all: select the agreed codes, never ALL"
    for code in sorted(AGREED_RUFF_SELECT - selected):
        yield f"ruff-select-missing: agreed code {code} is not selected"
    yield from _relaxing_lint_settings(lint)
    yield from _setting_mismatches(ruff, lint)


def _relaxing_lint_settings(lint: Config) -> Iterator[str]:
    if lint.get("per-file-ignores", {}) != AGREED_PER_FILE_IGNORES:
        yield (
            "ruff-extra-ignore: per-file-ignores must be exactly "
            f"{dict(AGREED_PER_FILE_IGNORES)}, got {lint.get('per-file-ignores')}"
        )
    for key in _RELAXING_LINT_KEYS:
        if lint.get(key):
            yield f"ruff-extra-ignore: lint.{key} is not allowed; suppress inline"
    for section in _THRESHOLD_SECTIONS:
        if section in lint:
            yield f"ruff-threshold: lint.{section} must keep Ruff's default limits"


def _setting_mismatches(ruff: Config, lint: Config) -> Iterator[str]:
    if ruff.get("line-length") != AGREED_LINE_LENGTH:
        yield f"ruff-setting: line-length must be {AGREED_LINE_LENGTH}"
    if lint.get("pydocstyle", {}).get("convention") != "google":
        yield "ruff-setting: pydocstyle convention must be google"
    banned = lint.get("flake8-tidy-imports", {}).get("banned-api", {})
    for api in sorted(AGREED_BANNED_APIS - banned.keys()):
        yield f"ruff-banned-api: {api} must stay banned (TID251)"


def _ty_violations(ty: Config) -> Iterator[str]:
    if ty.get("rules") != {"all": "error"}:
        yield f'ty-weakened: rules must be exactly all = "error", got {ty.get("rules")}'
    if "overrides" in ty:
        yield "ty-weakened: overrides are not allowed"


def _shadowing_configs(root: Path) -> Iterator[str]:
    """Nested configs would override the root one for their subtree."""
    for path in source_files(root, *_OTHER_CONFIG_NAMES, "pyproject.toml"):
        relative = path.relative_to(root)
        if path.name == "pyproject.toml":
            tools = _load(path).get("tool", {})
            for tool in ("ruff", "ty"):
                if tool in tools:
                    yield f"config-shadowed: {relative} has [tool.{tool}]"
        elif path.parent != root:
            yield f"config-shadowed: {relative} overrides the root config"


def _load(path: Path) -> Config:
    if not path.exists():
        return {}
    return tomllib.loads(path.read_text())


__all__ = [
    "AGREED_BANNED_APIS",
    "AGREED_LINE_LENGTH",
    "AGREED_PER_FILE_IGNORES",
    "AGREED_RUFF_SELECT",
    "config_violations",
]
