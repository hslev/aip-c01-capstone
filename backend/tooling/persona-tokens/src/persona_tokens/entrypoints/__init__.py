"""The Lambda's entry point and its composition root."""

from persona_tokens.entrypoints.compose import compose
from persona_tokens.entrypoints.handler import PersonaTokenHandler, handler
from persona_tokens.entrypoints.settings import Settings

__all__ = ["PersonaTokenHandler", "Settings", "compose", "handler"]
