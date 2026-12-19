"""Portfolio Analytics domain: pure value objects and rules, no I/O.

Skeleton placeholder (#43): later epics replace it with real domain code.
"""

from dataclasses import dataclass
from typing import override

_STATE_CODE_LENGTH = 2


class PortfolioAnalyticsError(Exception):
    """Category root of Portfolio Analytics errors (ADR 0003); never raised bare."""


class InvalidInput(PortfolioAnalyticsError, ValueError):
    """Category: the caller sent something the context can't accept (API 422)."""


@dataclass(kw_only=True)
class NotAStateCodeError(InvalidInput):
    """A Region that isn't a two-letter code. User input stays out of the message."""

    @override
    def __str__(self) -> str:
        """Say what was expected without echoing the input."""
        return "Region must be a two-letter state code"


@dataclass(frozen=True, slots=True, kw_only=True)
class Region:
    """One US state, identified by its two-letter upper-case postal code."""

    code: str

    def __post_init__(self) -> None:
        """Reject anything that is not a two-letter upper-case code."""
        if len(self.code) != _STATE_CODE_LENGTH or not (
            self.code.isalpha() and self.code.isupper()
        ):
            raise NotAStateCodeError


__all__ = ["InvalidInput", "NotAStateCodeError", "PortfolioAnalyticsError", "Region"]
