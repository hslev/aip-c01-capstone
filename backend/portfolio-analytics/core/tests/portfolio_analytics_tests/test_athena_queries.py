"""How the Athena adapter waits for a query and reports one that fails.

A scripted client instead of moto: moto's queries always succeed at once.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

import pytest
from botocore.exceptions import ClientError, TokenRetrievalError

from portfolio_analytics.adapters import AthenaQueries
from portfolio_analytics.application import (
    DependencyFailedError,
    DependencyUnavailableError,
)

if TYPE_CHECKING:
    from types_boto3_athena import AthenaClient

QUERY_ID = "q-1"


@dataclass(kw_only=True)
class ScriptedAthena:
    """Answers each status poll with the next scripted status, then the last one."""

    statuses: list[dict[str, Any]]
    pages: list[dict[str, Any]] = field(default_factory=list)
    start_error: Exception | None = None
    started: list[dict[str, str]] = field(default_factory=list)
    stopped: list[str] = field(default_factory=list)

    def start_query_execution(self, **request: str) -> dict[str, str]:
        """Accept the query, or fail the way the script says."""
        if self.start_error is not None:
            raise self.start_error
        self.started.append(request)
        return {"QueryExecutionId": QUERY_ID}

    def get_query_execution(self, **_: str) -> dict[str, Any]:
        """Return the next status."""
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return {"QueryExecution": {"Status": status}}

    def stop_query_execution(self, **request: str) -> None:
        """Remember which query was stopped."""
        self.stopped.append(request["QueryExecutionId"])

    def get_paginator(self, _: str) -> ScriptedAthena:
        """Stand in for the result paginator too."""
        return self

    def paginate(self, **_: str) -> list[dict[str, Any]]:
        """Return the scripted result pages."""
        return self.pages


def _queries(client: ScriptedAthena, timeout_s: float = 5) -> AthenaQueries:
    return AthenaQueries(
        client=cast("AthenaClient", client),
        workgroup="portfolio",
        timeout_s=timeout_s,
        poll_every_s=0,
    )


def _page(*rows: list[str | None]) -> dict[str, Any]:
    return {
        "ResultSet": {
            "Rows": [
                {"Data": [{} if v is None else {"VarCharValue": v} for v in row]}
                for row in rows
            ]
        }
    }


async def test_a_query_is_waited_for_and_its_pages_are_joined() -> None:
    """Results come in pages of 1,000 rows; only the first carries the header."""
    client = ScriptedAthena(
        statuses=[{"State": "QUEUED"}, {"State": "RUNNING"}, {"State": "SUCCEEDED"}],
        pages=[_page(["year", "paid"], ["2005", "1.50"]), _page(["2012", None])],
    )

    rows = await _queries(client).query("SELECT 1")

    assert rows == [{"year": "2005", "paid": "1.50"}, {"year": "2012", "paid": None}]
    assert client.started == [{"QueryString": "SELECT 1", "WorkGroup": "portfolio"}]


async def test_a_query_over_its_time_limit_is_stopped() -> None:
    """A query nobody waits for would keep scanning, and costing."""
    client = ScriptedAthena(statuses=[{"State": "RUNNING"}])

    with pytest.raises(DependencyUnavailableError, match=QUERY_ID):
        await _queries(client, timeout_s=0.05).run("SELECT 1")

    assert client.stopped == [QUERY_ID]


async def test_a_failed_query_names_its_id_and_never_its_reason() -> None:
    """Athena's reason quotes SQL and data; the ID is enough to look it up."""
    client = ScriptedAthena(
        statuses=[
            {
                "State": "FAILED",
                "StateChangeReason": "line 1: secret-value",
                "AthenaError": {"ErrorType": 1301, "Retryable": False},
            }
        ]
    )

    with pytest.raises(DependencyFailedError) as caught:
        await _queries(client).run("SELECT 1")

    assert QUERY_ID in str(caught.value)
    assert "1301" in str(caught.value)
    assert "secret-value" not in str(caught.value)


async def test_a_failure_athena_calls_retryable_is_unavailable() -> None:
    """The caller may simply try again, so the category must say so."""
    client = ScriptedAthena(
        statuses=[{"State": "FAILED", "AthenaError": {"Retryable": True}}]
    )

    with pytest.raises(DependencyUnavailableError):
        await _queries(client).run("SELECT 1")


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (
            ClientError(
                {"Error": {"Code": "TooManyRequestsException"}}, "StartQueryExecution"
            ),
            DependencyUnavailableError,
        ),
        (
            ClientError(
                {"Error": {"Code": "InvalidRequestException"}}, "StartQueryExecution"
            ),
            DependencyFailedError,
        ),
        (
            TokenRetrievalError(provider="sso", error_msg="expired"),
            DependencyFailedError,
        ),
    ],
)
async def test_a_refused_start_is_classified_by_whether_a_retry_helps(
    error: Exception, category: type[Exception]
) -> None:
    """Throttling passes; a bad request or an expired SSO session doesn't."""
    client = ScriptedAthena(statuses=[], start_error=error)

    with pytest.raises(category, match="athena StartQueryExecution"):
        await _queries(client).run("SELECT 1")
