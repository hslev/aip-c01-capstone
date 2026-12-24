"""Settings of the WebSocket's Lambdas, read once from ``CLAIMS_HANDLING_*``."""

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

    # The Cognito user pool, as its tokens name it, and the app clients whose users
    # may connect.
    token_issuer: str
    token_audiences: Annotated[tuple[str, ...], Field(min_length=1)]
    connections_table: str
    # Of the WebSocket API's stage, for sending: https, not wss.
    socket_endpoint: str
    region: Annotated[str, Field(validation_alias="AWS_REGION")]
    # Sizes the executor.
    concurrency: Annotated[int, Field(gt=0)] = 4
