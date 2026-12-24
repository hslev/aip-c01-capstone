"""Portfolio Analytics use cases, their ports and the errors callers handle.

``ReadRegion`` is a skeleton placeholder (#43): later epics replace it.
"""

from dataclasses import dataclass

from portfolio_analytics.application.nfip_history import (
    CheckNfipHistory,
    CheckNfipHistoryCommand,
    LoadNfipHistory,
    LoadNfipHistoryCommand,
    NfipHistoryChecked,
    TotalsDifferError,
)
from portfolio_analytics.application.ports import (
    DependencyFailedError,
    DependencyUnavailableError,
    HistoricalLossRecords,
    LossRecordTableMissingError,
    PinnedRefresh,
    SnapshotArchive,
    SnapshotConflictError,
    SnapshotMissingError,
)

# The domain types and categories callers need: they may not import the domain.
from portfolio_analytics.domain import (
    Conflict,
    InvalidInput,
    LossRecordTotals,
    NotFound,
    PortfolioAnalyticsError,
    Region,
    Unavailable,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RegionInput:
    """Command: a Region as a staff member typed it."""

    raw: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RegionRead:
    """The canonical Region."""

    region: Region


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadRegion:
    """Read a typed Region, ignoring case and surrounding whitespace."""

    async def __call__(self, cmd: RegionInput) -> RegionRead:
        """Normalise and validate the typed code."""
        return RegionRead(region=Region(code=cmd.raw.strip().upper()))


__all__ = [
    "CheckNfipHistory",
    "CheckNfipHistoryCommand",
    "Conflict",
    "DependencyFailedError",
    "DependencyUnavailableError",
    "HistoricalLossRecords",
    "InvalidInput",
    "LoadNfipHistory",
    "LoadNfipHistoryCommand",
    "LossRecordTableMissingError",
    "LossRecordTotals",
    "NfipHistoryChecked",
    "NotFound",
    "PinnedRefresh",
    "PortfolioAnalyticsError",
    "ReadRegion",
    "RegionInput",
    "RegionRead",
    "SnapshotArchive",
    "SnapshotConflictError",
    "SnapshotMissingError",
    "TotalsDifferError",
    "Unavailable",
]
