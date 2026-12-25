"""Settings of the pipeline Lambdas, read once from ``CLAIMS_HANDLING_*``."""

from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """What the functions work on. A role decides what each can use."""

    model_config = SettingsConfigDict(
        env_prefix="CLAIMS_HANDLING_",
        frozen=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_cluster_arn: str
    database_secret_arn: str
    database_name: str
    intake_bucket: str
    data_automation_project_arn: str
    data_automation_profile_arn: str
    # Where the sweeper looks up the test users.
    user_pool_id: str
    # Of a Proof of Loss. Every page read is paid for.
    page_limit: Annotated[int, Field(gt=0)] = 5
    region: Annotated[str, Field(validation_alias="AWS_REGION")]
    # Sizes the executor, the semaphore and the connection pool together.
    concurrency: Annotated[int, Field(gt=0)] = 4
    # How long the migrator and the sweeper wait for a paused cluster; keep it well
    # under the function's own timeout, which would hide the reason.
    wake_timeout_s: Annotated[int, Field(gt=0)] = 180
