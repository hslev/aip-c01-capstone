"""Portfolio Analytics domain: pure value objects and rules, no I/O.

``Region`` is a skeleton placeholder (#43): later epics replace it.
"""

from dataclasses import dataclass
from typing import override

from portfolio_analytics.domain.errors import (
    Conflict,
    InvalidInput,
    NotFound,
    PortfolioAnalyticsError,
    Unavailable,
    UpstreamError,
    UpstreamFailed,
)
from portfolio_analytics.domain.loss_records import LossRecordTotals

_STATE_CODE_LENGTH = 2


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


__all__ = [
    "Conflict",
    "InvalidInput",
    "LossRecordTotals",
    "NotAStateCodeError",
    "NotFound",
    "PortfolioAnalyticsError",
    "Region",
    "Unavailable",
    "UpstreamError",
    "UpstreamFailed",
]
