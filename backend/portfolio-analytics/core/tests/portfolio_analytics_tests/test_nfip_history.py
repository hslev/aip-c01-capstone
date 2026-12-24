"""Loading the historical NFIP Loss Records, and proving the load is exact."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from portfolio_analytics.application import (
    CheckNfipHistory,
    CheckNfipHistoryCommand,
    LoadNfipHistory,
    LoadNfipHistoryCommand,
    LossRecordTotals,
    SnapshotConflictError,
    TotalsDifferError,
)
from portfolio_analytics.domain import Conflict

from .builders import refresh, totals
from .fakes import InMemoryLossRecords, InMemorySnapshots


@dataclass(kw_only=True)
class World:
    """The use cases over fakes."""

    snapshots: InMemorySnapshots
    table: InMemoryLossRecords
    load: LoadNfipHistory
    check: CheckNfipHistory


def _world(loaded: LossRecordTotals) -> World:
    snapshots = InMemorySnapshots()
    table = InMemoryLossRecords(after_rebuild=loaded, snapshots=snapshots)
    check = CheckNfipHistory(loss_records=table)
    return World(
        snapshots=snapshots,
        table=table,
        check=check,
        load=LoadNfipHistory(snapshots=snapshots, loss_records=table, check=check),
    )


async def test_load_keeps_the_snapshot_and_reports_the_loss_records() -> None:
    """The happy path: archive, rebuild, then the totals match the pin."""
    world = _world(totals())

    result = await world.load(
        LoadNfipHistoryCommand(refresh=refresh(), expected=totals())
    )

    assert world.snapshots.stored == {date(2026, 11, 16): refresh().md5}
    assert world.table.rebuilt_from == [date(2026, 11, 16)]
    assert (result.row_count, result.years) == (3, 2)


async def test_loading_the_same_refresh_twice_is_harmless() -> None:
    """A failed load is fixed by running it again, so a rerun must work."""
    world = _world(totals())
    command = LoadNfipHistoryCommand(refresh=refresh(), expected=totals())

    await world.load(command)
    result = await world.load(command)

    assert result.row_count == totals().row_count
    assert len(world.snapshots.stored) == 1


async def test_a_different_file_for_a_stored_refresh_leaves_the_table_alone() -> None:
    """Snapshots are our archive: a conflicting file must stop before the rebuild."""
    world = _world(totals())
    world.snapshots.stored[date(2026, 11, 16)] = "another-md5"

    with pytest.raises(SnapshotConflictError, match="2026-11-16"):
        await world.load(LoadNfipHistoryCommand(refresh=refresh(), expected=totals()))

    assert world.table.rebuilt_from == []


@pytest.mark.parametrize(
    ("loaded", "named"),
    [
        (totals(row_count=2), "row count: expected 3, got 2"),
        (
            totals(as_of_min=datetime(2026, 11, 15, tzinfo=UTC)),
            "earliest asofdate: expected 2026-11-16",
        ),
        (
            totals(as_of_max=datetime(2026, 11, 17, tzinfo=UTC)),
            "latest asofdate: expected 2026-11-16",
        ),
        (
            totals(rows_by_year={2005: 1, 2012: 2}),
            "rows in 2005: expected 2, got 1",
        ),
        (totals(rows_by_year={2005: 2}), "rows in 2012: expected 1, got None"),
        (
            totals(rows_by_year={2005: 2, 2012: 1, 2013: 1}),
            "rows in 2013: expected None, got 1",
        ),
        (
            totals(decimal_sums={"amountpaidonbuildingclaim": Decimal("1500.26")}),
            "sum of amountpaidonbuildingclaim: expected 1500.25, got 1500.26",
        ),
        (
            totals(decimal_sums={}),
            "sum of amountpaidonbuildingclaim: expected 1500.25, got None",
        ),
    ],
)
async def test_any_total_that_differs_from_the_pin_fails_the_load(
    loaded: LossRecordTotals, named: str
) -> None:
    """A wrong cast or a lost row must fail loudly and name what is off."""
    world = _world(loaded)

    with pytest.raises(TotalsDifferError) as caught:
        await world.load(LoadNfipHistoryCommand(refresh=refresh(), expected=totals()))

    assert named in str(caught.value)
    assert isinstance(caught.value, Conflict)


async def test_check_alone_never_rebuilds_the_table() -> None:
    """The cloud test re-checks the deployed table without replacing it."""
    world = _world(totals())
    world.table.current = totals()

    result = await world.check(CheckNfipHistoryCommand(expected=totals()))

    assert result.row_count == totals().row_count
    assert world.table.rebuilt_from == []


def test_equal_sums_with_different_scales_do_not_differ() -> None:
    """Athena and DuckDB may print 1500.250 and 1500.25; the money is the same."""
    actual = totals(decimal_sums={"amountpaidonbuildingclaim": Decimal("1500.250")})

    assert actual.differences_from(totals()) == ()
