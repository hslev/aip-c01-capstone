"""Why a request got no token, by the categories of ADR 0003.

A category is only ever a base class; what is raised is one of its leaves. None of
them carries what the caller sent.
"""

from dataclasses import dataclass


@dataclass(kw_only=True)
class PersonaTokensError(Exception):
    """An expected failure of this service."""


@dataclass(kw_only=True)
class Forbidden(PersonaTokensError):
    """The caller may not have a Persona's token."""


@dataclass(kw_only=True)
class InvalidInput(PersonaTokensError):
    """The request can't be understood."""


@dataclass(kw_only=True)
class NotFound(PersonaTokensError):
    """What was asked for doesn't exist."""


@dataclass(kw_only=True)
class Unavailable(PersonaTokensError):
    """Something this service depends on is busy; trying again can help."""


@dataclass(kw_only=True)
class UpstreamFailed(PersonaTokensError):
    """Something this service depends on failed for good."""


@dataclass(kw_only=True)
class NotADeveloperError(Forbidden):
    """The caller isn't in the ``developer`` group."""


@dataclass(kw_only=True)
class OtherClientError(Forbidden):
    """The caller didn't sign in on the site."""


@dataclass(kw_only=True)
class MalformedRequestError(InvalidInput):
    """The body isn't JSON with one Persona id in it."""


@dataclass(kw_only=True)
class UnknownPersonaError(NotFound):
    """There is no such Persona."""


@dataclass(kw_only=True)
class BusyError(Unavailable):
    """SSM or Cognito throttled us, was down or couldn't be reached."""


@dataclass(kw_only=True)
class NotSetUpError(UpstreamFailed):
    """The Persona's user can't sign in with the stored password, or has none."""
