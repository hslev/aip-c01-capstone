"""The Data API helper: value mapping, transactions and what each failure means."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from botocore.exceptions import ConnectTimeoutError

from capstone_platform.data_api import (
    DataApiError,
    DatabaseResumingError,
    DatabaseUnavailableError,
    Json,
    StatementFailedError,
    UniqueViolationError,
    UnsupportedValueError,
    wait_until_awake,
)
from capstone_platform_tests.rds_data import FakeRdsData, aws_error, database

ITEM_ID = UUID("0190163d-8694-739b-aea5-966c26f8ad91")


async def test_parameters_carry_the_type_postgres_needs() -> None:
    """Without a hint, Postgres would compare a uuid or date column with text."""
    client = FakeRdsData()
    moment = datetime(2026, 1, 1, 1, 30, tzinfo=timezone(timedelta(hours=2)))

    await database(client).execute(
        "select 1",
        {
            "id": ITEM_ID,
            "day": date(2025, 9, 28),
            "at": moment,
            "score": Decimal("0.987"),
            "boxes": Json(value=[1]),
            "flag": True,
            "n": 3,
            "s": "x",
            "none": None,
        },
    )

    ((_, call),) = client.calls
    assert {p["name"]: (p["value"], p.get("typeHint")) for p in call["parameters"]} == {
        "id": ({"stringValue": str(ITEM_ID)}, "UUID"),
        "day": ({"stringValue": "2025-09-28"}, "DATE"),
        "at": ({"stringValue": "2025-12-31 23:30:00.000000"}, "TIMESTAMP"),
        "score": ({"stringValue": "0.987"}, "DECIMAL"),
        "boxes": ({"stringValue": "[1]"}, "JSON"),
        "flag": ({"booleanValue": True}, None),
        "n": ({"longValue": 3}, None),
        "s": ({"stringValue": "x"}, None),
        "none": ({"isNull": True}, None),
    }


async def test_rows_come_back_as_python_values_by_column_label() -> None:
    """Callers must never see wire shapes, and an `AS` alias is the name they chose."""
    columns = ["uuid", "date", "timestamptz", "numeric", "jsonb", "int8", "bool"]
    client = FakeRdsData(
        respond=lambda _sql: {
            "columnMetadata": [
                *({"name": "x", "label": t, "typeName": t} for t in columns),
                {"name": "note", "label": "note", "typeName": "text"},
            ],
            "records": [
                [
                    {"stringValue": str(ITEM_ID)},
                    {"stringValue": "2025-09-28"},
                    {"stringValue": "2025-01-02 03:04:05.12345"},
                    {"stringValue": "0.987"},
                    {"stringValue": '{"a": 1}'},
                    {"longValue": 7},
                    {"booleanValue": False},
                    {"isNull": True},
                ]
            ],
        }
    )

    assert await database(client).execute("select ...") == [
        {
            "uuid": ITEM_ID,
            "date": date(2025, 9, 28),
            "timestamptz": datetime(2025, 1, 2, 3, 4, 5, 123450, tzinfo=UTC),
            "numeric": Decimal("0.987"),
            "jsonb": {"a": 1},
            "int8": 7,
            "bool": False,
            "note": None,
        }
    ]


async def test_a_naive_time_is_refused() -> None:
    """The wire has no offset, so a local time would be stored as if it were UTC."""
    with pytest.raises(UnsupportedValueError, match="naive"):
        await database(FakeRdsData()).execute(
            "select 1",
            {"at": datetime(2026, 1, 1)},  # noqa: DTZ001 -- the naive value under test (expires 2027-12-31)
        )


async def test_a_transaction_commits_when_its_block_ends() -> None:
    """Statements of one unit of work must share the transaction."""
    client = FakeRdsData()

    async with database(client).transaction() as tx:
        await tx.execute("insert ...")

    assert client.operations == ["begin", "execute", "commit"]
    assert client.calls[1][1]["transactionId"] == "tx-1"


async def test_a_transaction_rolls_back_when_its_block_raises() -> None:
    """A half-done unit of work must leave nothing behind."""
    client = FakeRdsData(respond=lambda _sql: aws_error("BadRequestException"))

    with pytest.raises(StatementFailedError):
        async with database(client).transaction() as tx:
            await tx.execute("insert ...")

    assert client.operations == ["begin", "execute", "rollback"]


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (aws_error("DatabaseResumingException"), DatabaseResumingError),
        (aws_error("ThrottlingException"), DatabaseUnavailableError),
        (aws_error("StatementTimeoutException"), DatabaseUnavailableError),
        (aws_error("SomethingNew", status=503), DatabaseUnavailableError),
        (ConnectTimeoutError(endpoint_url="https://x"), DatabaseUnavailableError),
        (
            aws_error("DatabaseErrorException", "ERROR: x; SQLState: 23505"),
            UniqueViolationError,
        ),
        (
            aws_error("DatabaseErrorException", "ERROR: x; SQLState: 42703"),
            StatementFailedError,
        ),
    ],
)
async def test_each_failure_says_whether_asking_again_helps(
    answer: Exception, expected: type[DataApiError]
) -> None:
    """Adapters map these to categories, so waking up must not look like a bug."""
    client = FakeRdsData(respond=lambda _sql: answer)

    with pytest.raises(expected):
        await database(client).execute("select 1")


async def test_an_error_never_quotes_the_value_postgres_quotes() -> None:
    """Postgres prints the offending row in its message, which can end up in logs."""
    planted = "Key (policy_number)=(FL12345678) already exists."
    client = FakeRdsData(
        respond=lambda _sql: aws_error(
            "DatabaseErrorException", f"ERROR: x {planted}; SQLState: 23514"
        )
    )

    with pytest.raises(StatementFailedError) as caught:
        await database(client).execute("select 1")

    assert "FL12345678" not in f"{caught.value} {caught.value!r}"
    assert "23514" in str(caught.value)


async def test_waiting_ends_when_the_cluster_has_woken() -> None:
    """A deploy right after five idle minutes meets a paused cluster."""
    answers = iter([aws_error("DatabaseResumingException"), {}])
    client = FakeRdsData(respond=lambda _sql: next(answers))

    await wait_until_awake(database(client), timeout_s=1, pause_s=0)

    assert client.operations == ["execute", "execute"]


async def test_waiting_gives_up_at_its_deadline() -> None:
    """The caller's own Lambda timeout would otherwise hide the reason."""
    client = FakeRdsData(respond=lambda _sql: aws_error("DatabaseResumingException"))

    with pytest.raises(DatabaseResumingError):
        await wait_until_awake(database(client), timeout_s=0, pause_s=0.01)
