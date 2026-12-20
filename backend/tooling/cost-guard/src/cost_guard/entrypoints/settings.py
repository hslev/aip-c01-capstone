"""cost-guard settings, read once from the Lambda environment (``COST_GUARD_*``)."""

import re
from typing import Annotated

from pydantic import Field, PositiveInt, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError


class InvalidSettingsError(ValueError):
    """A ``COST_GUARD_*`` variable is missing or malformed."""


class Settings(BaseSettings):
    """What the guard targets and spares.

    ``COST_GUARD_EXCLUDED_ROLES`` is a JSON array, not a comma list: IAM role
    names may contain commas. It must not be empty, since that would deny the
    guard's own role and lock out the reset path.
    ``COST_GUARD_DENY_POLICY_ARN`` is the bootstrap stack's managed deny-all
    policy, the only one the guard's IAM rights let it attach.
    """

    model_config = SettingsConfigDict(
        env_prefix="COST_GUARD_", frozen=True, extra="ignore"
    )

    project: Annotated[str, Field(min_length=1)]
    excluded_roles: Annotated[
        frozenset[Annotated[str, Field(min_length=1)]], Field(min_length=1)
    ]
    deny_policy_arn: Annotated[str, Field(pattern=r"^arn:aws:iam::\d{12}:policy/.+$")]
    tag_key: str = "Project"
    denied_tag_key: str = "CostGuardDenied"
    # Sizes the adapter semaphore, the executor and the botocore pool together.
    concurrency: PositiveInt = 8


def load_settings() -> Settings:
    """Parse the ``COST_GUARD_*`` variables from the environment.

    Raises:
        InvalidSettingsError: a variable is missing or malformed. The message
            names the variables only, never their values.
    """
    try:
        return Settings()
    except ValidationError as exc:
        fields = {str(error["loc"][0]) for error in exc.errors()}
        raise InvalidSettingsError(_message(fields)) from exc
    except SettingsError as exc:  # a complex value (JSON) that doesn't parse
        fields = set(re.findall(r'field "(\w+)"', str(exc)))
        raise InvalidSettingsError(_message(fields)) from exc


def _message(fields: set[str]) -> str:
    names = sorted(f"COST_GUARD_{field.upper()}" for field in fields)
    return f"invalid or missing: {', '.join(names)}"
