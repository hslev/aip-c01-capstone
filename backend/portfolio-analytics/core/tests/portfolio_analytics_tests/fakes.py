"""In-memory fakes of the historical-load ports."""

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from portfolio_analytics.application import (
    LossRecordTableMissingError,
    SnapshotConflictError,
    SnapshotMissingError,
)

if TYPE_CHECKING:
    from datetime import date
    from pathlib import Path

    from portfolio_analytics.application import LossRecordTotals, PinnedRefresh


@dataclass(kw_only=True)
class InMemorySnapshots:
    """Raw snapshots by refresh date; keeps each file's MD5, and its bytes if any."""

    stored: dict[date, str] = field(default_factory=dict)
    contents: dict[date, bytes] = field(default_factory=dict)

    async def store(self, refresh: PinnedRefresh) -> None:
        """Keep the first file of a refresh; refuse a different one."""
        kept = self.stored.setdefault(refresh.refreshed_on, refresh.md5)
        if kept != refresh.md5:
            raise SnapshotConflictError(refreshed_on=refresh.refreshed_on)
        # The use-case tests name a file that doesn't exist.
        if refresh.file.is_file():
            self.contents.setdefault(refresh.refreshed_on, refresh.file.read_bytes())

    async def restore(self, refreshed_on: date, target: Path) -> None:
        """Write back the bytes that were stored."""
        if refreshed_on not in self.contents:
            raise SnapshotMissingError(refreshed_on=refreshed_on)
        await asyncio.to_thread(target.write_bytes, self.contents[refreshed_on])


@dataclass(kw_only=True)
class InMemoryLossRecords:
    """A table whose totals after a rebuild are decided by the test.

    ``failure`` makes every call fail with it.
    """

    after_rebuild: LossRecordTotals
    snapshots: InMemorySnapshots
    current: LossRecordTotals | None = None
    failure: Exception | None = None
    rebuilt_from: list[date] = field(default_factory=list)

    async def rebuild(self, refreshed_on: date) -> None:
        """Rebuild from a snapshot, which must have been stored first."""
        self._check_available()
        assert refreshed_on in self.snapshots.stored
        self.rebuilt_from.append(refreshed_on)
        self.current = self.after_rebuild

    async def totals(self) -> LossRecordTotals:
        """Totals of whatever the table holds now."""
        self._check_available()
        if self.current is None:
            raise LossRecordTableMissingError(table="in memory")
        return self.current

    def _check_available(self) -> None:
        if self.failure is not None:
            raise self.failure
