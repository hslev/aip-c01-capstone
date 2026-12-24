"""Settings of the pipeline Lambdas, read once from ``CLAIMS_HANDLING_*``."""

from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Which database the functions work on."""

    model_config = SettingsConfigDict(
        env_prefix="CLAIMS_HANDLING_",
        frozen=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_cluster_arn: str
    database_secret_arn: str
    database_name: str
    # Sizes the executor, the semaphore and the connection pool together.
    concurrency: Annotated[int, Field(gt=0)] = 4
    # How long the migrator waits for a paused cluster; keep it well under the
    # function's own timeout, which would hide the reason.
    wake_timeout_s: Annotated[int, Field(gt=0)] = 180
