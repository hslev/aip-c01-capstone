"""Settings of the API Lambda, read once from ``CLAIMS_HANDLING_*``."""

from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Which database and which table the API works on."""

    model_config = SettingsConfigDict(
        env_prefix="CLAIMS_HANDLING_",
        frozen=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_cluster_arn: str
    database_secret_arn: str
    database_name: str
    idempotency_table: str
    # Sizes the executor, the semaphore and the connection pool together.
    concurrency: Annotated[int, Field(gt=0)] = 4
