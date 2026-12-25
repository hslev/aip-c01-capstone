"""Migrations: only what Atlas signed is applied, once, in order."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest

from capstone_platform.data_api import StatementFailedError
from capstone_platform.migrations import (
    AppliedMigrationChangedError,
    Migration,
    MigrationOutOfOrderError,
    TamperedMigrationsError,
    apply_migrations,
    load_migrations,
    split_statements,
)
from capstone_platform_tests.rds_data import FakeRdsData, aws_error, database

if TYPE_CHECKING:
    from pathlib import Path

# `atlas migrate hash` wrote this for the two files below (atlas 1.4.0).
SIGNED = {
    "1_a.sql": "create table a(id int);\n",
    "2_b.sql": "create table b(id int);\n",
    "atlas.sum": (
        "h1:fT/HyYBhRwbaLcnCFUNTM7+igsXKlShoDW3yGiV25nQ=\n"
        "1_a.sql h1:hT/J4TqQglrbtvCtUjg2wtEq7KdkAc9OneTdWurEGws=\n"
        "2_b.sql h1:IqI1HTB+W3lcvm0irHU4TrtAG47Yr8Oicklm8tnifvE=\n"
    ),
}


def _write(folder: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (folder / name).write_text(text)
    return folder


def _now() -> datetime:
    return datetime(2026, 1, 2, tzinfo=UTC)


def _migration(name: str, *, checksum: str = "sum") -> Migration:
    return Migration(name=name, checksum=checksum, statements=(f"create {name}",))


def _database_with(applied: dict[str, str]) -> FakeRdsData:
    """A database whose ``schema_migrations`` holds ``applied`` (none: no table)."""

    def respond(sql: str) -> dict[str, Any]:
        if "to_regclass" in sql:
            return _rows([{"present": bool(applied)}])
        if sql.startswith("SELECT version"):
            return _rows([{"version": v, "checksum": c} for v, c in applied.items()])
        return {}

    return FakeRdsData(respond=respond)


def _rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    names = list(rows[0]) if rows else []
    return {
        "columnMetadata": [{"name": n, "label": n, "typeName": "text"} for n in names],
        "records": [
            [
                {"booleanValue": v} if isinstance(v, bool) else {"stringValue": v}
                for v in row.values()
            ]
            for row in rows
        ],
    }


def test_a_signed_folder_loads_in_version_order(tmp_path: Path) -> None:
    """The hash scheme must match what the real Atlas writes, or nothing deploys."""
    migrations = load_migrations(_write(tmp_path, SIGNED))

    assert [m.name for m in migrations] == ["1_a.sql", "2_b.sql"]
    assert migrations[0].statements == ("create table a(id int)",)


@pytest.mark.parametrize(
    "change",
    [
        {"1_a.sql": "create table a(id int, extra int);\n"},
        {"3_c.sql": "create table c(id int);\n"},
        {"atlas.sum": SIGNED["atlas.sum"].replace("h1:fT", "h1:xx")},
    ],
    ids=["edited", "added", "total"],
)
def test_a_tampered_folder_is_refused(tmp_path: Path, change: dict[str, str]) -> None:
    """A hand edit after signing must never reach the database."""
    with pytest.raises(TamperedMigrationsError):
        load_migrations(_write(tmp_path, SIGNED | change))


def test_a_removed_file_is_refused(tmp_path: Path) -> None:
    """A migration left out of the zip would leave the schema short of the code."""
    _write(tmp_path, SIGNED)
    (tmp_path / "2_b.sql").unlink()

    with pytest.raises(TamperedMigrationsError, match=r"2_b\.sql"):
        load_migrations(tmp_path)


def test_statements_end_at_a_line_ending_semicolon() -> None:
    """The Data API takes one statement a call, and a literal may hold a `;`."""
    assert split_statements(
        "-- Create a\nCREATE TABLE a (\n  s text DEFAULT 'x;y'\n);\n-- done\n"
    ) == ("-- Create a\nCREATE TABLE a (\n  s text DEFAULT 'x;y'\n)",)


def test_a_delimiter_directive_keeps_a_function_body_whole() -> None:
    """A body has `;` at line ends, so Atlas marks such a file with a delimiter."""
    sql = "-- atlas:delimiter \\n\\n\nCREATE FUNCTION f();\nEND;\n\nSELECT 1;\n"

    assert split_statements(sql) == ("CREATE FUNCTION f();\nEND;", "SELECT 1;")


async def test_only_new_files_are_applied_each_in_its_own_transaction() -> None:
    """A second apply must be a no-op for what the database already has."""
    client = _database_with({"1": "sum"})

    applied = await apply_migrations(
        database(client), [_migration("1"), _migration("2")], now=_now
    )

    assert applied == ["2"]
    assert "create 1" not in client.statements
    assert "create 2" in client.statements
    assert client.statements[-1].startswith("INSERT INTO schema_migrations")
    assert client.operations.count("commit") == 2  # noqa: PLR2004 -- one per file (expires 2027-12-31)


async def test_a_file_changed_after_it_was_applied_fails_the_run() -> None:
    """Even if it was signed again: this database ran the old contents."""
    client = _database_with({"1": "old"})

    with pytest.raises(AppliedMigrationChangedError):
        await apply_migrations(database(client), [_migration("1")], now=_now)

    assert client.operations[-1] == "rollback"


async def test_a_new_file_older_than_an_applied_one_fails_the_run() -> None:
    """Two branches merged out of order: Atlas never tested that sequence."""
    client = _database_with({"2": "sum"})

    with pytest.raises(MigrationOutOfOrderError):
        await apply_migrations(database(client), [_migration("1")], now=_now)


async def test_a_failing_statement_leaves_the_file_unapplied() -> None:
    """Half a file applied could be neither retried nor recorded."""
    respond = _database_with({"1": "sum"}).respond
    client = FakeRdsData(
        respond=lambda sql: (
            aws_error("DatabaseErrorException") if sql == "create 2" else respond(sql)
        )
    )

    with pytest.raises(StatementFailedError):
        await apply_migrations(database(client), [_migration("2")], now=_now)

    assert client.operations[-1] == "rollback"
    assert not any("INSERT" in sql for sql in client.statements)
