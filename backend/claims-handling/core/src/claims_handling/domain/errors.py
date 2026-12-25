"""Claims Handling's error categories (ADR 0003): what a failure means to the caller."""

from dataclasses import dataclass


class ClaimsHandlingError(Exception):
    """Root of every Claims Handling error; never raised bare."""


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldProblem:
    """One value the caller has to change: which field, and a stable code for why."""

    field: str
    code: str


class InvalidInput(ClaimsHandlingError, ValueError):
    """Category: the caller sent something the context can't accept (API 422)."""

    def field_problems(self) -> tuple[FieldProblem, ...]:
        """Name the fields to change, never their values; none when no field fits."""
        return ()


class NotFound(ClaimsHandlingError, LookupError):
    """Category: it doesn't exist, or the caller may not know that it does (404)."""


class Conflict(ClaimsHandlingError):
    """Category: the request doesn't fit the current state (409)."""


class Forbidden(ClaimsHandlingError, PermissionError):
    """Category: the caller's role doesn't allow it (403)."""


@dataclass(kw_only=True)
class UpstreamError(ClaimsHandlingError):
    """A dependency itself failed. Never raised bare."""

    dependency: str


class Unavailable(UpstreamError):
    """Category: a dependency can't answer now; asking again may work (503)."""


class UpstreamFailed(UpstreamError):
    """Category: a dependency failed for good; asking again won't help (502)."""
