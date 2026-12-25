"""A fake Data API client: scripted answers in the shapes AWS documents.

It stands in for the wire only. Whether Postgres accepts a statement is checked
against Floci (``test_data_api_floci.py``).
"""

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from capstone_platform.data_api import DataApi

if TYPE_CHECKING:
    from collections.abc import Callable

type Answer = dict[str, Any] | Exception


def aws_error(code: str, message: str = "", *, status: int = 400) -> ClientError:
    """The exception boto3 raises for an AWS error response."""
    return ClientError(
        {
            "Error": {"Code": code, "Message": message},
            "ResponseMetadata": {"HTTPStatusCode": status},
        },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
        "ExecuteStatement",
    )


@dataclass
class FakeRdsData:
    """Answers ``execute_statement`` through ``respond`` and records every call."""

    respond: Callable[[str], Answer] = lambda _sql: {}
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    @property
    def operations(self) -> list[str]:
        """The names of the calls made, in order."""
        return [name for name, _ in self.calls]

    @property
    def statements(self) -> list[str]:
        """The SQL sent, in order."""
        return [kw["sql"] for name, kw in self.calls if name == "execute"]

    def execute_statement(self, **kwargs: Any) -> dict[str, Any]:  # noqa: ANN401 -- mirrors boto3's keyword-only call (expires 2027-12-31)
        """Record the statement, then give the scripted answer."""
        self.calls.append(("execute", kwargs))
        answer = self.respond(kwargs["sql"])
        if isinstance(answer, Exception):
            raise answer
        return answer

    def begin_transaction(self, **kwargs: Any) -> dict[str, Any]:  # noqa: ANN401 -- as above (expires 2027-12-31)
        """Open the one transaction these tests need."""
        self.calls.append(("begin", kwargs))
        return {"transactionId": "tx-1"}

    def commit_transaction(self, **kwargs: Any) -> dict[str, Any]:  # noqa: ANN401 -- as above (expires 2027-12-31)
        """Record the commit."""
        self.calls.append(("commit", kwargs))
        return {"transactionStatus": "Transaction Committed"}

    def rollback_transaction(self, **kwargs: Any) -> dict[str, Any]:  # noqa: ANN401 -- as above (expires 2027-12-31)
        """Record the rollback."""
        self.calls.append(("rollback", kwargs))
        return {"transactionStatus": "Rollback Complete"}


def database(client: FakeRdsData) -> DataApi:
    """A ``DataApi`` over the fake client."""
    return DataApi(
        client=client,  # ty: ignore[invalid-argument-type] -- the fake has the four calls DataApi makes (expires 2027-12-31)
        cluster_arn="arn:aws:rds:us-east-1:123456789012:cluster:c",
        secret_arn="arn:aws:secretsmanager:us-east-1:123456789012:secret:s",  # noqa: S106 -- an ARN, not a secret (expires 2027-12-31)
        database="db",
        limit=asyncio.Semaphore(2),
    )
