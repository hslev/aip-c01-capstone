"""Load the historical NFIP Loss Records and check them against the pin."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from portfolio_analytics.domain import Conflict

if TYPE_CHECKING:
    from portfolio_analytics.application.ports import (
        HistoricalLossRecords,
        PinnedRefresh,
        SnapshotArchive,
    )
    from portfolio_analytics.domain import LossRecordTotals


@dataclass(kw_only=True)
class TotalsDifferError(Conflict):
    """The table doesn't add up to the pinned refresh, so it can't be trusted."""

    differences: tuple[str, ...]

    @override
    def __str__(self) -> str:
        """List every total that is off."""
        return "the table differs from the pin:\n  " + "\n  ".join(self.differences)


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckNfipHistoryCommand:
    """Compare the table with these totals."""

    expected: LossRecordTotals


@dataclass(frozen=True, slots=True, kw_only=True)
class NfipHistoryChecked:
    """The table matches the pin exactly; its size, for the operator."""

    row_count: int
    years: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckNfipHistory:
    """Prove that the table holds exactly the pinned refresh; changes nothing."""

    loss_records: HistoricalLossRecords

    async def __call__(self, cmd: CheckNfipHistoryCommand) -> NfipHistoryChecked:
        """Compare every total.

        Raises:
            TotalsDifferError: at least one total isn't the expected one.
        """
        actual = await self.loss_records.totals()
        if differences := actual.differences_from(cmd.expected):
            raise TotalsDifferError(differences=differences)
        return NfipHistoryChecked(
            row_count=actual.row_count, years=len(actual.rows_by_year)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class LoadNfipHistoryCommand:
    """Load this refresh, which must add up to ``expected``."""

    refresh: PinnedRefresh
    expected: LossRecordTotals


@dataclass(frozen=True, slots=True, kw_only=True)
class LoadNfipHistory:
    """Archive the pinned refresh, rebuild the table from it and check the result."""

    snapshots: SnapshotArchive
    loss_records: HistoricalLossRecords
    check: CheckNfipHistory

    async def __call__(self, cmd: LoadNfipHistoryCommand) -> NfipHistoryChecked:
        """Run the load; safe to repeat.

        Raises:
            SnapshotConflictError: the archive holds another file for this refresh.
            TotalsDifferError: the rebuilt table doesn't match the pin.
        """
        await self.snapshots.store(cmd.refresh)
        await self.loss_records.rebuild(cmd.refresh.refreshed_on)
        return await self.check(CheckNfipHistoryCommand(expected=cmd.expected))


__all__ = [
    "CheckNfipHistory",
    "CheckNfipHistoryCommand",
    "LoadNfipHistory",
    "LoadNfipHistoryCommand",
    "NfipHistoryChecked",
    "TotalsDifferError",
]
