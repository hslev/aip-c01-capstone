"""Who may become a Persona, and the categories of what can go wrong."""

from persona_tokens.domain.caller import (
    Caller,
    NotADeveloperError,
    OtherClientError,
    require_developer,
)
from persona_tokens.domain.errors import (
    Forbidden,
    InvalidInput,
    NotFound,
    PersonaTokensError,
    Unavailable,
    UpstreamError,
    UpstreamFailed,
)

__all__ = [
    "Caller",
    "Forbidden",
    "InvalidInput",
    "NotADeveloperError",
    "NotFound",
    "OtherClientError",
    "PersonaTokensError",
    "Unavailable",
    "UpstreamError",
    "UpstreamFailed",
    "require_developer",
]
