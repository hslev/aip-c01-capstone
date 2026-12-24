"""Postgres over the RDS Data API: Python values in, Python values out (ADR 0005).

The Data API speaks its own wire types and has no connection to hold. This module
hides both: callers send SQL with ``:named`` parameters and get rows as dicts of
Python values. It knows no table and raises only its own technical errors, which
each context's adapters translate into their categories.
"""

import asyncio
import json
import re
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Protocol, override
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Mapping

    from types_boto3_rds_data import RDSDataServiceClient
    from types_boto3_rds_data.literals import TypeHintType
    from types_boto3_rds_data.type_defs import (
        ColumnMetadataTypeDef,
        ExecuteStatementRequestTypeDef,
        FieldOutputTypeDef,
        SqlParameterTypeDef,
    )

type SqlValue = str | int | bool | UUID | date | datetime | Decimal | Json | None
type Row = Mapping[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class Json:
    """A value for a ``jsonb`` column; a bare dict or list would be ambiguous."""

    value: object


@dataclass(kw_only=True)
class DataApiError(Exception):
    """A Data API call failed. Never raised bare.

    Messages carry the operation and codes only: Postgres quotes column values
    in its own messages.
    """

    operation: str

    @override
    def __str__(self) -> str:
        return f"Data API {self.operation} failed"


@dataclass(kw_only=True)
class DatabaseResumingError(DataApiError):
    """The cluster was paused at 0 ACU and is waking up; ask again in seconds."""


@dataclass(kw_only=True)
class DatabaseUnavailableError(DataApiError):
    """The database or the Data API can't answer now (throttled, timed out, down)."""


@dataclass(kw_only=True)
class UniqueViolationError(DataApiError):
    """A row with that key already exists (SQLSTATE 23505)."""


@dataclass(kw_only=True)
class StatementFailedError(DataApiError):
    """Postgres or the Data API refused the call; asking again won't help."""

    code: str
    sqlstate: str | None = None

    @override
    def __str__(self) -> str:
        return f"Data API {self.operation} refused: {self.sqlstate or self.code}"


@dataclass(kw_only=True)
class UnsupportedValueError(DataApiError):
    """A parameter or column type this helper has no mapping for."""

    type_name: str

    @override
    def __str__(self) -> str:
        return f"Data API {self.operation}: no mapping for type {self.type_name}"


class SqlExecutor(Protocol):
    """Runs one statement: on its own (``DataApi``) or inside a ``Transaction``."""

    async def execute(
        self, sql: str, params: Mapping[str, SqlValue] | None = None
    ) -> list[Row]:
        """Run ``sql`` and return its rows; empty for a statement without any.

        Raises:
            DatabaseResumingError: the cluster is waking from a pause.
            DatabaseUnavailableError: no answer now; the outcome may be unknown.
            UniqueViolationError: the statement repeats a unique key.
            StatementFailedError: anything else Postgres refused.
            UnsupportedValueError: a type without a mapping.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class DataApi:
    """One database behind the Data API; implements ``SqlExecutor``.

    ``limit`` bounds concurrent calls and must not exceed the client's
    ``max_pool_connections`` or the executor's workers.
    """

    client: RDSDataServiceClient
    cluster_arn: str
    secret_arn: str
    database: str
    limit: asyncio.Semaphore

    async def execute(
        self, sql: str, params: Mapping[str, SqlValue] | None = None
    ) -> list[Row]:
        """Run one statement, committed on its own."""
        return await self._execute(sql, params or {}, transaction_id=None)

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[Transaction]:
        """Commit when the block ends, roll back when it raises.

        A failed rollback never hides the block's own error: the Data API drops
        an idle transaction by itself after three minutes.
        """
        begun = await self._call(
            "BeginTransaction",
            lambda: self.client.begin_transaction(
                resourceArn=self.cluster_arn,
                secretArn=self.secret_arn,
                database=self.database,
            ),
        )
        transaction_id = begun["transactionId"]
        try:
            yield Transaction(database=self, transaction_id=transaction_id)
        except BaseException:
            with suppress(DataApiError):
                await self._call(
                    "RollbackTransaction",
                    lambda: self.client.rollback_transaction(
                        resourceArn=self.cluster_arn,
                        secretArn=self.secret_arn,
                        transactionId=transaction_id,
                    ),
                )
            raise
        await self._call(
            "CommitTransaction",
            lambda: self.client.commit_transaction(
                resourceArn=self.cluster_arn,
                secretArn=self.secret_arn,
                transactionId=transaction_id,
            ),
        )

    async def _execute(
        self,
        sql: str,
        params: Mapping[str, SqlValue],
        *,
        transaction_id: str | None,
    ) -> list[Row]:
        parameters = [_to_parameter(name, value) for name, value in params.items()]

        def run() -> list[Row]:
            request: ExecuteStatementRequestTypeDef = {
                "resourceArn": self.cluster_arn,
                "secretArn": self.secret_arn,
                "database": self.database,
                "sql": sql,
                "parameters": parameters,
                "includeResultMetadata": True,
            }
            if transaction_id is not None:
                request["transactionId"] = transaction_id
            response = self.client.execute_statement(**request)
            columns = response.get("columnMetadata", [])
            return [
                {
                    column.get("label") or column["name"]: _to_python(column, field)
                    for column, field in zip(columns, record, strict=True)
                }
                for record in response.get("records", [])
            ]

        return await self._call("ExecuteStatement", run)

    async def _call[T](self, operation: str, fn: Callable[[], T]) -> T:
        async with self.limit:
            try:
                return await asyncio.to_thread(fn)
            except ClientError as exc:
                raise _classify(operation, exc) from exc
            except BotoCoreError as exc:  # connect/read timeouts, no route
                raise DatabaseUnavailableError(operation=operation) from exc


@dataclass(frozen=True, slots=True, kw_only=True)
class Transaction:
    """Statements that commit together; implements ``SqlExecutor``."""

    database: DataApi
    transaction_id: str

    async def execute(
        self, sql: str, params: Mapping[str, SqlValue] | None = None
    ) -> list[Row]:
        """Run one statement inside this transaction."""
        return await self.database._execute(
            sql, params or {}, transaction_id=self.transaction_id
        )


async def wait_until_awake(
    database: SqlExecutor, *, timeout_s: float, pause_s: float = 2
) -> None:
    """Wake a paused cluster and return once it answers.

    For work nobody is waiting on, such as migrations; a request should fail as
    unavailable instead, because waking takes longer than a gateway waits.

    Raises:
        DatabaseResumingError: still waking after ``timeout_s``.
        DataApiError: it failed for another reason, which waiting won't fix.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while True:
        try:
            await database.execute("SELECT 1")
        except DatabaseResumingError:
            if loop.time() + pause_s > deadline:
                raise
            await asyncio.sleep(pause_s)
        else:
            return


_UNAVAILABLE_CODES = frozenset(
    {
        "DatabaseUnavailableException",
        "HttpEndpointNotEnabledException",
        "InternalServerErrorException",
        "RequestTimeout",
        "ServiceUnavailableError",
        "StatementTimeoutException",
        "ThrottlingException",
        "TooManyRequestsException",
    }
)
_HTTP_SERVER_ERROR = 500
_UNIQUE_VIOLATION = "23505"
# The Data API appends the state to Postgres's message; Floci leaves it out, so
# the one state we act on is also known by Postgres's own fixed wording.
_SQLSTATE = re.compile(r"SQLState: (\w{5})")
_UNIQUE_WORDING = "ERROR: duplicate key value violates unique constraint"


def _classify(operation: str, error: ClientError) -> DataApiError:
    code = error.response["Error"].get("Code", "")
    message = error.response["Error"].get("Message", "")
    http_status = error.response["ResponseMetadata"]["HTTPStatusCode"]
    if code == "DatabaseResumingException":
        return DatabaseResumingError(operation=operation)
    if code in _UNAVAILABLE_CODES or http_status >= _HTTP_SERVER_ERROR:
        return DatabaseUnavailableError(operation=operation)
    # Last match: the state is appended, so nothing quoted before it can win.
    states = _SQLSTATE.findall(message)
    sqlstate = states[-1] if states else None
    if sqlstate == _UNIQUE_VIOLATION or message.startswith(_UNIQUE_WORDING):
        return UniqueViolationError(operation=operation)
    return StatementFailedError(operation=operation, code=code, sqlstate=sqlstate)


def _to_parameter(name: str, value: SqlValue) -> SqlParameterTypeDef:
    match value:
        case None:
            return {"name": name, "value": {"isNull": True}}
        case bool():  # before int: a bool is an int
            return {"name": name, "value": {"booleanValue": value}}
        case int():
            return {"name": name, "value": {"longValue": value}}
        case str():
            return {"name": name, "value": {"stringValue": value}}
        case _:
            text, hint = _hinted_text(value)
            return {"name": name, "value": {"stringValue": text}, "typeHint": hint}


def _hinted_text(
    value: UUID | date | datetime | Decimal | Json,
) -> tuple[str, TypeHintType]:
    # Types that travel as text: without the hint Postgres would see plain text.
    match value:
        case UUID():
            return str(value), "UUID"
        case Decimal():
            return str(value), "DECIMAL"
        case datetime():  # before date: a datetime is a date
            return _utc_text(value), "TIMESTAMP"
        case date():
            return value.isoformat(), "DATE"
        case Json():
            return json.dumps(value.value), "JSON"
        case _:
            raise UnsupportedValueError(
                operation="ExecuteStatement", type_name=type(value).__name__
            )


def _utc_text(moment: datetime) -> str:
    # The wire format has no offset and the session runs in UTC, so a naive time
    # would silently be read as UTC.
    if moment.tzinfo is None:
        raise UnsupportedValueError(
            operation="ExecuteStatement", type_name="naive datetime"
        )
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


def _utc_moment(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


# Column types that arrive as text and mean something else.
_FROM_TEXT: Mapping[str, Callable[[str], Any]] = {
    "uuid": UUID,
    "date": date.fromisoformat,
    "timestamptz": _utc_moment,
    "numeric": Decimal,
    "json": json.loads,
    "jsonb": json.loads,
}


def _to_python(column: ColumnMetadataTypeDef, field: FieldOutputTypeDef) -> object:
    if field.get("isNull", False):
        return None
    type_name = column.get("typeName", "")
    if "stringValue" in field:
        return _FROM_TEXT.get(type_name, str)(field["stringValue"])
    if "longValue" in field:
        return field["longValue"]
    if "booleanValue" in field:
        return field["booleanValue"]
    raise UnsupportedValueError(operation="ExecuteStatement", type_name=type_name)
