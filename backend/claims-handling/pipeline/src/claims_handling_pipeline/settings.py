"""Settings of this package's Lambdas, read once from ``CLAIMS_HANDLING_*``.

Two classes, because no function gets both environments: the functions around the
Policy's index can't reach a Claim, and the index is made after the migrator ran.
"""

from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_FROM_ENVIRONMENT = SettingsConfigDict(
    env_prefix="CLAIMS_HANDLING_",
    frozen=True,
    extra="ignore",
    hide_input_in_errors=True,
)


class Settings(BaseSettings):
    """What the functions work on. A role decides what each can use."""

    model_config = _FROM_ENVIRONMENT

    database_cluster_arn: str
    database_secret_arn: str
    database_name: str
    # The login of the Policy's search index; the migrator sets its password.
    policy_index_secret_arn: str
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


class PolicyIndexSettings(BaseSettings):
    """What the search and the indexing of the Policy work on."""

    model_config = _FROM_ENVIRONMENT

    database_cluster_arn: str
    database_name: str
    # The only login they have: of the user that reaches the index and no Claim.
    policy_index_secret_arn: str
    knowledge_base_id: str
    data_source_id: str
    reranker_arn: str
    agent_bucket: str
    region: Annotated[str, Field(validation_alias="AWS_REGION")]
    concurrency: Annotated[int, Field(gt=0)] = 4
    # How long a search waits for a paused cluster, and how long the indexing waits for
    # it and then for the job; both stay well under the functions' own timeouts.
    search_wake_timeout_s: Annotated[int, Field(gt=0)] = 60
    index_timeout_s: Annotated[int, Field(gt=0)] = 240
