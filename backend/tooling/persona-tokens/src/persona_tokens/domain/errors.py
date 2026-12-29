"""Why a request got no token, by the categories of ADR 0003.

A category is only ever a base class; what is raised is one of its leaves. None of
them carries what the caller sent.
"""

from dataclasses import dataclass


class PersonaTokensError(Exception):
    """Root of this service's expected failures; never raised bare."""


class Forbidden(PersonaTokensError, PermissionError):
    """Category: the caller may not have a Persona's token."""


class InvalidInput(PersonaTokensError, ValueError):
    """Category: the request can't be understood."""


class NotFound(PersonaTokensError, LookupError):
    """Category: what was asked for doesn't exist."""


@dataclass(kw_only=True)
class UpstreamError(PersonaTokensError):
    """A dependency itself failed. Never raised bare."""

    dependency: str


class Unavailable(UpstreamError):
    """Category: a dependency can't answer now; trying again can help."""


class UpstreamFailed(UpstreamError):
    """Category: a dependency failed for good; trying again won't help."""
