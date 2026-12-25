"""An Athena that runs the load's real SQL on DuckDB, files and all.

It stands in for the boto3 Athena client, over moto's S3 and Glue. moto accepts
any SQL and Floci can't run an Iceberg CTAS, so this is what tests the SQL
offline. It is as strict as Athena where a load can go wrong: a raw column whose
declared type isn't the file's, a column type Iceberg tables don't have, and a
table location that already holds files. Where Athena and DuckDB really differ
(Hive DDL, the WITH clause) it translates; every SELECT runs as it is.
"""

import re
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import duckdb

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from types_boto3_glue import GlueClient
    from types_boto3_s3 import S3Client

# Hive type in the raw table's DDL -> the Parquet types Athena reads it from.
_HIVE_TYPES = {
    "boolean": "BOOLEAN",
    "smallint": "SMALLINT",
    "int": "INTEGER",
    "bigint": "BIGINT",
    "string": "VARCHAR",
    "date": "DATE",
    "timestamp": "TIMESTAMP WITH TIME ZONE",
}
# https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-supported-data-types.html
_ICEBERG_TYPES = re.compile(
    r"BOOLEAN|INTEGER|BIGINT|DOUBLE|FLOAT|DECIMAL\(\d+,\d+\)|DATE|TIMESTAMP|VARCHAR|BLOB"
)
_TABLE = r"(?P<database>\w+)\.(?P<table>\w+)"


class QueryError(Exception):
    """The statement would fail on Athena."""


@dataclass(kw_only=True)
class AthenaOnDuckDb:
    """The few Athena client calls the adapter makes."""

    s3: S3Client
    glue: GlueClient
    # Where the raw table's files are downloaded to.
    folder: Path
    db: duckdb.DuckDBPyConnection = field(default_factory=duckdb.connect)
    results: dict[str, list[list[str | None]] | None] = field(default_factory=dict)
    # Why each failed query failed, for a readable test failure.
    failures: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Start with the stack's two databases and no tables."""
        for database in ("portfolio_raw", "portfolio"):
            self.db.execute(f"CREATE SCHEMA {database}")
            self.glue.create_database(DatabaseInput={"Name": database})

    def start_query_execution(self, **request: str) -> dict[str, str]:
        """Run the statement now; its status tells whether it worked."""
        query_id = f"query-{len(self.results)}"
        try:
            self.results[query_id] = self._execute(request["QueryString"])
        except (QueryError, duckdb.Error) as exc:
            self.failures.append(str(exc))
            self.results[query_id] = None
        return {"QueryExecutionId": query_id}

    def get_query_execution(self, **request: str) -> dict[str, Any]:
        """Report a finished query."""
        failed = self.results[request["QueryExecutionId"]] is None
        status = (
            {"State": "FAILED", "AthenaError": {"ErrorType": 1, "Retryable": False}}
            if failed
            else {"State": "SUCCEEDED"}
        )
        return {"QueryExecution": {"Status": status}}

    def get_paginator(self, _: str) -> AthenaOnDuckDb:
        """Stand in for the result paginator too."""
        return self

    def paginate(self, **request: str) -> list[dict[str, Any]]:
        """Return the rows as one page, NULL as a cell without a value."""
        rows = self.results[request["QueryExecutionId"]] or []
        return [
            {
                "ResultSet": {
                    "Rows": [
                        {"Data": [{} if v is None else {"VarCharValue": v} for v in r]}
                        for r in rows
                    ]
                }
            }
        ]

    def _execute(self, sql: str) -> list[list[str | None]]:
        statements: list[tuple[str, Callable[[re.Match[str]], None]]] = [
            (rf"DROP TABLE IF EXISTS {_TABLE}", self._drop),
            (
                rf"CREATE EXTERNAL TABLE {_TABLE} \((?P<columns>.*)\)\s+"
                r"STORED AS PARQUET\s+LOCATION '(?P<location>[^']+)'",
                self._create_external,
            ),
            (
                rf"CREATE TABLE {_TABLE}\s+WITH \((?P<options>.*?)\n\) AS\s+"
                r"(?P<select>SELECT.*)",
                self._create_iceberg,
            ),
        ]
        for pattern, run in statements:
            if match := re.fullmatch(pattern, sql.strip(), re.DOTALL):
                run(match)
                return []
        cursor = self.db.execute(sql)
        header: list[str | None] = [column[0] for column in cursor.description or []]
        return [
            header,
            *(
                [None if value is None else str(value) for value in row]
                for row in cursor.fetchall()
            ),
        ]

    def _drop(self, match: re.Match[str]) -> None:
        database, table = match["database"], match["table"]
        kind = "VIEW" if database == "portfolio_raw" else "TABLE"
        self.db.execute(f"DROP {kind} IF EXISTS {database}.{table}")
        try:
            self.glue.delete_table(DatabaseName=database, Name=table)
        except self.glue.exceptions.EntityNotFoundException:
            return

    def _create_external(self, match: re.Match[str]) -> None:
        bucket, prefix = _bucket_and_prefix(match["location"])
        folder = self.folder / uuid.uuid4().hex
        folder.mkdir()
        for i, key in enumerate(self._keys(bucket, prefix)):
            self.s3.download_file(bucket, key, str(folder / f"{i}.parquet"))
        source = f"read_parquet('{folder}/*.parquet')"
        actual = {
            name.lower(): kind
            for name, kind, *_ in self.db.execute(f"DESCRIBE FROM {source}").fetchall()
        }
        declared = dict(
            line.strip().rstrip(",").split(" ", 1)
            for line in match["columns"].strip().splitlines()
        )
        columns = []
        for name, hive in declared.items():
            expected = _HIVE_TYPES.get(hive, hive.upper().replace(" ", ""))
            if actual.get(name) != expected:
                msg = f"{name}: declared {hive}, file has {actual.get(name)}"
                raise QueryError(msg)
            # Athena reads a UTC-adjusted timestamp as its UTC wall clock.
            zone = " AT TIME ZONE 'UTC'" if hive == "timestamp" else ""
            columns.append(f"{name}{zone} AS {name}")
        self.db.execute(
            f"CREATE VIEW {match['database']}.{match['table']} AS "  # noqa: S608 -- a view takes no parameters (expires 2027-12-31)
            f"SELECT {', '.join(columns)} FROM {source}"
        )
        self._register(match, "EXTERNAL_TABLE", {"classification": "parquet"})

    def _create_iceberg(self, match: re.Match[str]) -> None:
        options = dict(
            re.findall(r"^\s+(\w+) = (.+?),?$", match["options"], re.MULTILINE)
        )
        if (options["table_type"], options["is_external"]) != ("'ICEBERG'", "false"):
            msg = "not an Iceberg table"
            raise QueryError(msg)
        if self._keys(*_bucket_and_prefix(options["location"].strip("'"))):
            msg = "the table location isn't empty"
            raise QueryError(msg)
        name = f"{match['database']}.{match['table']}"
        self.db.execute(f"CREATE TABLE {name} AS {match['select']}")
        for column, kind, *_ in self.db.execute(f"DESCRIBE {name}").fetchall():
            if not _ICEBERG_TYPES.fullmatch(kind):
                msg = f"{column}: Iceberg tables have no {kind}"
                raise QueryError(msg)
        self._register(
            match,
            "EXTERNAL_TABLE",
            {"table_type": "ICEBERG", "partitioning": options["partitioning"]},
        )

    def _register(
        self, match: re.Match[str], kind: str, parameters: dict[str, str]
    ) -> None:
        self.glue.create_table(
            DatabaseName=match["database"],
            TableInput={
                "Name": match["table"],
                "TableType": kind,
                "Parameters": parameters,
            },
        )

    def _keys(self, bucket: str, prefix: str) -> list[str]:
        listed = self.s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
        return [entry.get("Key", "") for entry in listed.get("Contents", [])]


def _bucket_and_prefix(location: str) -> tuple[str, str]:
    url = urlsplit(location)
    return url.netloc, url.path.removeprefix("/")


__all__ = ["AthenaOnDuckDb"]
