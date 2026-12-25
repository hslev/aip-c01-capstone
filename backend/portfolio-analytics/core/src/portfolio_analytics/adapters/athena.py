"""Run SQL in an Athena workgroup and read its result."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from portfolio_analytics.adapters.aws_errors import translated
from portfolio_analytics.application import (
    DependencyFailedError,
    DependencyUnavailableError,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from types_boto3_athena import AthenaClient
    from types_boto3_athena.type_defs import QueryExecutionTypeDef


@dataclass(frozen=True, slots=True, kw_only=True)
class AthenaQueries:
    """One workgroup, which decides the engine, result location and scan limit.

    ``timeout_s`` bounds each statement: a query still running then is stopped,
    so nothing keeps scanning after its caller has given up.
    """

    client: AthenaClient
    workgroup: str
    timeout_s: float = 600
    poll_every_s: float = 1

    async def run(self, sql: str) -> str:
        """Run one statement to the end and return its query ID.

        Raises:
            DependencyUnavailableError: Athena timed out or says to retry.
            DependencyFailedError: Athena rejected or failed the statement.
        """
        started = await self._call(
            "StartQueryExecution",
            lambda: self.client.start_query_execution(
                QueryString=sql, WorkGroup=self.workgroup
            ),
        )
        query_id = started["QueryExecutionId"]
        try:
            async with asyncio.timeout(self.timeout_s):
                execution = await self._wait(query_id)
        except TimeoutError as exc:
            await self._stop(query_id)
            raise DependencyUnavailableError(
                dependency="athena", operation="query", query_id=query_id
            ) from exc
        except asyncio.CancelledError:
            await self._stop(query_id)
            raise
        _raise_unless_succeeded(execution, query_id)
        return query_id

    async def query(self, sql: str) -> list[dict[str, str | None]]:
        """Run one SELECT and return its rows, each value as Athena prints it."""
        query_id = await self.run(sql)
        pages = await self._call(
            "GetQueryResults",
            lambda: list(
                self.client.get_paginator("get_query_results").paginate(
                    QueryExecutionId=query_id
                )
            ),
        )
        rows = [
            [cell.get("VarCharValue") for cell in row.get("Data", [])]
            for page in pages
            for row in page["ResultSet"].get("Rows", [])
        ]
        # A SELECT's first row holds the column names.
        names = [name or "" for name in rows[0]]
        return [dict(zip(names, row, strict=True)) for row in rows[1:]]

    async def _wait(self, query_id: str) -> QueryExecutionTypeDef:
        while True:
            execution = (
                await self._call(
                    "GetQueryExecution",
                    lambda: self.client.get_query_execution(QueryExecutionId=query_id),
                )
            )["QueryExecution"]
            if _state(execution) not in {"QUEUED", "RUNNING"}:
                return execution
            await asyncio.sleep(self.poll_every_s)

    async def _stop(self, query_id: str) -> None:
        await self._call(
            "StopQueryExecution",
            lambda: self.client.stop_query_execution(QueryExecutionId=query_id),
        )

    async def _call[T](self, operation: str, fn: Callable[[], T]) -> T:
        try:
            return await asyncio.to_thread(fn)
        except (ClientError, BotoCoreError) as exc:
            raise translated(exc, dependency="athena", operation=operation) from exc


def _state(execution: QueryExecutionTypeDef) -> str:
    return execution.get("Status", {}).get("State", "FAILED")


def _raise_unless_succeeded(execution: QueryExecutionTypeDef, query_id: str) -> None:
    state = _state(execution)
    if state == "SUCCEEDED":
        return
    error = execution.get("Status", {}).get("AthenaError", {})
    if error.get("Retryable", False):
        raise DependencyUnavailableError(
            dependency="athena", operation="query", query_id=query_id
        )
    # The reason can quote the SQL and its data, so only the numeric type is kept.
    raise DependencyFailedError(
        dependency="athena",
        operation="query",
        code=f"{state}, error type {error.get('ErrorType', 'unknown')}",
        query_id=query_id,
    )


__all__ = ["AthenaQueries"]
