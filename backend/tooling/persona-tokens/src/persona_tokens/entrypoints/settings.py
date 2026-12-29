"""Settings of the Persona token Lambda, read once from ``PERSONA_TOKENS_*``."""

from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

type _Text = Annotated[str, Field(min_length=1)]


class Settings(BaseSettings):
    """Whom the service serves, and whom it signs in."""

    model_config = SettingsConfigDict(
        env_prefix="PERSONA_TOKENS_",
        frozen=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    user_pool_id: _Text
    # The site's app client: only its users are served.
    web_client_id: _Text
    # The Cognito group whose members may become a Persona.
    developer_group: _Text
    # The app client the Personas' users sign in through.
    machine_client_id: _Text
    # The ids in the web app's personas.json, which the stack reads.
    persona_ids: Annotated[frozenset[_Text], Field(min_length=1)]
    # A Persona's user is called <prefix><id>.
    username_prefix: _Text
    # A Persona's password is in the parameter <prefix>/<id>/password.
    password_prefix: Annotated[str, Field(pattern=r"^/.*[^/]$")]
    region: Annotated[str, Field(validation_alias="AWS_REGION")]
