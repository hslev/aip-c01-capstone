"""Ports of the historical NFIP load, and the errors they raise."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

from portfolio_analytics.domain import Conflict, NotFound, Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from datetime import date
    from pathlib import Path

    from portfolio_analytics.domain import LossRecordTotals


@dataclass(frozen=True, slots=True, kw_only=True)
class PinnedRefresh:
    """One refresh of FEMA's NFIP file, as pinned: the local copy and its MD5."""

    file: Path
    refreshed_on: date
    md5: str


@dataclass(kw_only=True)
class SnapshotConflictError(Conflict):
    """A different file is already archived for this refresh; snapshots never change."""

    refreshed_on: date

    @override
    def __str__(self) -> str:
        """Name the refresh."""
        return (
            f"the raw snapshot of refresh {self.refreshed_on} "
            "doesn't have the pinned checksum"
        )


@dataclass(kw_only=True)
class SnapshotMissingError(NotFound):
    """No file is archived for this refresh."""

    refreshed_on: date

    @override
    def __str__(self) -> str:
        """Name the refresh."""
        return f"there is no raw snapshot of refresh {self.refreshed_on}"


@dataclass(kw_only=True)
class LossRecordTableMissingError(NotFound):
    """A Loss Record table isn't in the catalog."""

    table: str

    @override
    def __str__(self) -> str:
        """Name the table."""
        return f"table {self.table} doesn't exist"


@dataclass(kw_only=True)
class DependencyUnavailableError(Unavailable):
    """An AWS service throttled, timed out or couldn't be reached."""

    dependency: str
    operation: str
    # The Athena query, when there is one: its page in the console says more.
    query_id: str | None = None

    @override
    def __str__(self) -> str:
        """Name the call."""
        return _call(self.dependency, self.operation, self.query_id, "unavailable")


@dataclass(kw_only=True)
class DependencyFailedError(UpstreamFailed):
    """An AWS service rejected or failed a call; the same call will fail again."""

    dependency: str
    operation: str
    code: str
    query_id: str | None = None

    @override
    def __str__(self) -> str:
        """Name the call and the service's error code, never its message."""
        return _call(
            self.dependency, self.operation, self.query_id, f"failed ({self.code})"
        )


def _call(dependency: str, operation: str, query_id: str | None, what: str) -> str:
    query = f" for query {query_id}" if query_id is not None else ""
    return f"{dependency} {operation} {what}{query}"


class SnapshotArchive(Protocol):
    """The untouched copy of every refresh we ever loaded."""

    async def store(self, refresh: PinnedRefresh) -> None:
        """Archive the file under its refresh date, unchanged.

        Storing the same file again does nothing. Nothing is ever replaced.

        Raises:
            SnapshotConflictError: that refresh holds a different file.
            DependencyUnavailableError: the store can't be reached for now.
            DependencyFailedError: the store refused the call.
        """
        ...

    async def restore(self, refreshed_on: date, target: Path) -> None:
        """Write the archived file of this refresh to ``target``.

        A failure can leave part of the file there, and nothing is verified:
        give it a scratch path, then check the pin.

        Raises:
            SnapshotMissingError: that refresh was never archived.
            DependencyUnavailableError: the store can't be reached for now.
            DependencyFailedError: the store refused the call.
        """
        ...


class HistoricalLossRecords(Protocol):
    """The table of historical NFIP Loss Records."""

    async def rebuild(self, refreshed_on: date) -> None:
        """Replace the whole table with the archived refresh.

        The table is missing while this runs, and stays missing if it fails;
        running it again is the fix.

        Raises:
            DependencyUnavailableError: a query timed out or can be retried.
            DependencyFailedError: a query failed for good.
        """
        ...

    async def totals(self) -> LossRecordTotals:
        """Add up what the table holds now.

        Raises:
            LossRecordTableMissingError: nothing has been loaded.
            DependencyUnavailableError: the query timed out or can be retried.
            DependencyFailedError: the query failed for good.
        """
        ...


__all__ = [
    "DependencyFailedError",
    "DependencyUnavailableError",
    "HistoricalLossRecords",
    "LossRecordTableMissingError",
    "PinnedRefresh",
    "SnapshotArchive",
    "SnapshotConflictError",
    "SnapshotMissingError",
]
