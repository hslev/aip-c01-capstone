"""In-memory fakes of the historical-load ports."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from portfolio_analytics.application import SnapshotConflictError

if TYPE_CHECKING:
    from datetime import date

    from portfolio_analytics.application import LossRecordTotals, PinnedRefresh


@dataclass(kw_only=True)
class InMemorySnapshots:
    """Raw snapshots by refresh date; keeps each file's MD5."""

    stored: dict[date, str] = field(default_factory=dict)

    async def store(self, refresh: PinnedRefresh) -> None:
        """Keep the first file of a refresh; refuse a different one."""
        kept = self.stored.setdefault(refresh.refreshed_on, refresh.md5)
        if kept != refresh.md5:
            raise SnapshotConflictError(refreshed_on=refresh.refreshed_on)


@dataclass(kw_only=True)
class InMemoryLossRecords:
    """A table whose totals after a rebuild are decided by the test."""

    after_rebuild: LossRecordTotals
    snapshots: InMemorySnapshots
    current: LossRecordTotals | None = None
    rebuilt_from: list[date] = field(default_factory=list)

    async def rebuild(self, refreshed_on: date) -> None:
        """Rebuild from a snapshot, which must have been stored first."""
        assert refreshed_on in self.snapshots.stored
        self.rebuilt_from.append(refreshed_on)
        self.current = self.after_rebuild

    async def totals(self) -> LossRecordTotals:
        """Totals of whatever the table holds now."""
        assert self.current is not None
        return self.current
