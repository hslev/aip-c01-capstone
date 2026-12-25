"""Settings of the API Lambda, read once from ``CLAIMS_HANDLING_*``."""

from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """What the API works on: a database, a table and the bucket for uploads."""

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
    intake_bucket: str
    # Lambda sets it; the bucket's address, which a grant names, depends on it.
    region: Annotated[str, Field(validation_alias="AWS_REGION")]
    # Sizes the executor, the semaphore and the connection pool together.
    concurrency: Annotated[int, Field(gt=0)] = 4
