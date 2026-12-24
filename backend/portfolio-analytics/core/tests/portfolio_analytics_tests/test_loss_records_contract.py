"""``HistoricalLossRecords`` behaves the same in the fake and on Athena.

The adapter runs on a stand-in that knows no SQL, only which tables a statement drops
and creates. What the SQL itself does is tested in the ``admin`` package, on DuckDB.
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any, cast, override

import boto3
import pytest

from portfolio_analytics.adapters import AthenaNfipLossRecords, AthenaQueries
from portfolio_analytics.application import (
    DependencyFailedError,
    DependencyUnavailableError,
    LossRecordTableMissingError,
)

from .builders import refresh, totals
from .fakes import InMemoryLossRecords, InMemorySnapshots

if TYPE_CHECKING:
    from types_boto3_athena import AthenaClient
    from types_boto3_glue import GlueClient

    from portfolio_analytics.application import HistoricalLossRecords

REFRESHED_ON = date(2026, 11, 16)

type Failure = type[DependencyUnavailableError | DependencyFailedError]


class LossRecordsContract(ABC):
    """What the table of historical Loss Records promises."""

    @abstractmethod
    async def loss_records(
        self, failure: Failure | None = None
    ) -> HistoricalLossRecords:
        """The port, with nothing loaded.

        A rebuild loads what ``totals()`` adds up to. With ``failure``, one has been
        loaded, and every query from then on ends in it.
        """

    async def test_a_rebuild_replaces_what_was_there(self) -> None:
        """A second load must not double the Loss Records."""
        table = await self.loss_records()

        await table.rebuild(REFRESHED_ON)
        await table.rebuild(REFRESHED_ON)

        assert await table.totals() == totals()

    async def test_there_are_no_totals_before_the_first_load(self) -> None:
        """Zeros would look like a load that lost everything."""
        table = await self.loss_records()

        with pytest.raises(LossRecordTableMissingError):
            await table.totals()

    @pytest.mark.parametrize(
        "failure", [DependencyUnavailableError, DependencyFailedError]
    )
    async def test_a_failure_says_whether_to_run_it_again(
        self, failure: Failure
    ) -> None:
        """The operator reruns the load after one of them, and looks after the other."""
        table = await self.loss_records(failure)

        with pytest.raises(failure):
            await table.rebuild(REFRESHED_ON)
        with pytest.raises(failure):
            await table.totals()


class TestInMemoryLossRecords(LossRecordsContract):
    """The fake honours the contract."""

    @override
    async def loss_records(
        self, failure: Failure | None = None
    ) -> HistoricalLossRecords:
        """The snapshot it rebuilds from is stored already."""
        snapshots = InMemorySnapshots()
        await snapshots.store(refresh(refreshed_on=REFRESHED_ON))
        table = InMemoryLossRecords(after_rebuild=totals(), snapshots=snapshots)
        if failure is DependencyUnavailableError:
            table.failure = DependencyUnavailableError(
                dependency="memory", operation="query"
            )
        elif failure is DependencyFailedError:
            table.failure = DependencyFailedError(
                dependency="memory", operation="query", code="planted"
            )
        return table


@pytest.mark.usefixtures("moto")
class TestAthenaNfipLossRecords(LossRecordsContract):
    """The adapter honours the contract on the stand-in, and on moto's Glue."""

    @override
    async def loss_records(
        self, failure: Failure | None = None
    ) -> HistoricalLossRecords:
        """Queries fail as Athena reports it, once a table is there."""
        glue = boto3.session.Session().client("glue")
        for database in ("portfolio_raw", "portfolio"):
            glue.create_database(DatabaseInput={"Name": database})
        athena = _CatalogOnlyAthena(glue=glue)
        table = AthenaNfipLossRecords(
            athena=AthenaQueries(
                client=cast("AthenaClient", athena),
                workgroup="portfolio",
                poll_every_s=0,
            ),
            glue=glue,
            bucket="lake",
        )
        if failure is not None:
            await table.rebuild(REFRESHED_ON)
            athena.status = {
                "State": "FAILED",
                "AthenaError": {"Retryable": failure is DependencyUnavailableError},
            }
        return table


@dataclass(kw_only=True)
class _CatalogOnlyAthena:
    """Drops and creates tables in Glue, and answers any SELECT with ``totals()``."""

    glue: GlueClient
    # How every query ends.
    status: dict[str, Any] | None = None

    def start_query_execution(self, *, QueryString: str, **_: str) -> dict[str, str]:  # noqa: N803 -- the SDK's name (expires 2027-12-31)
        """Run the statement now."""
        if match := re.match(
            r"(DROP|CREATE).* TABLE (?:IF EXISTS )?(\w+)\.(\w+)", QueryString.strip()
        ):
            verb, database, table = match.groups()
            if verb == "CREATE":
                self.glue.create_table(
                    DatabaseName=database, TableInput={"Name": table}
                )
            elif self._has(database, table):
                self.glue.delete_table(DatabaseName=database, Name=table)
        return {"QueryExecutionId": "q-1"}

    def _has(self, database: str, table: str) -> bool:
        tables = self.glue.get_tables(DatabaseName=database)["TableList"]
        return table in {found["Name"] for found in tables}

    def get_query_execution(self, **_: str) -> dict[str, Any]:
        """Report a finished query."""
        return {"QueryExecution": {"Status": self.status or {"State": "SUCCEEDED"}}}

    def get_paginator(self, _: str) -> _CatalogOnlyAthena:
        """Stand in for the result paginator too."""
        return self

    def paginate(self, **_: str) -> list[dict[str, Any]]:
        """The rows that add up to ``totals()``: two in 2005, and one in 2012."""
        as_of = "2026-11-16 00:00:00.000000"
        rows = [
            ["yearofloss", "row_count", "as_of_min", "as_of_max", f"sum_{_PAID}"],
            ["2005", "2", as_of, as_of, "1000.25"],
            ["2012", "1", as_of, as_of, "500.00"],
        ]
        cells = [{"Data": [{"VarCharValue": value} for value in row]} for row in rows]
        return [{"ResultSet": {"Rows": cells}}]


_PAID = "amountpaidonbuildingclaim"
