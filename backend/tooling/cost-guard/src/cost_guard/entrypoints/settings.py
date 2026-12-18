"""cost-guard settings, read once from the Lambda environment."""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


class InvalidSettingsError(ValueError):
    """A ``COST_GUARD_*`` variable is missing or malformed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Settings:
    """What the guard targets and spares.

    Stdlib, not pydantic-settings: pydantic-core is a compiled wheel, and the
    zip must stay pure Python to pass the build's import smoke test.
    """

    project_tag_value: str
    excluded_roles: frozenset[str]
    project_tag_key: str = "Project"
    policy_name: str = "cost-guard-deny-all"
    concurrency: int = 8

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        """Parse the ``COST_GUARD_*`` variables.

        Raises:
            InvalidSettingsError: a variable is missing or malformed.
        """
        return cls(
            project_tag_value=_required(env, "COST_GUARD_PROJECT"),
            excluded_roles=_excluded_roles(_required(env, "COST_GUARD_EXCLUDED_ROLES")),
            project_tag_key=env.get("COST_GUARD_TAG_KEY", "Project"),
            policy_name=env.get("COST_GUARD_POLICY_NAME", "cost-guard-deny-all"),
            concurrency=_positive_int(env.get("COST_GUARD_CONCURRENCY", "8")),
        )


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "")
    if not value:
        msg = f"{name} is required"
        raise InvalidSettingsError(msg)
    return value


def _excluded_roles(raw: str) -> frozenset[str]:
    # A JSON array, not a comma list: IAM role names may contain commas.
    try:
        names = json.loads(raw)
    except json.JSONDecodeError as exc:
        msg = "COST_GUARD_EXCLUDED_ROLES must be a JSON array of role names"
        raise InvalidSettingsError(msg) from exc
    if (
        not isinstance(names, list)
        or not names
        or not all(isinstance(n, str) and n for n in names)
    ):
        # Empty would deny the guard's own role and lock out the reset path.
        msg = "COST_GUARD_EXCLUDED_ROLES must be a non-empty JSON array of role names"
        raise InvalidSettingsError(msg)
    return frozenset(names)


def _positive_int(raw: str) -> int:
    if not raw.isdigit() or int(raw) < 1:
        msg = "COST_GUARD_CONCURRENCY must be a positive integer"
        raise InvalidSettingsError(msg)
    return int(raw)
