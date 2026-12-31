"""What a database failure looks like to a use case."""

import asyncio

import pytest
from botocore.exceptions import ClientError

from capstone_platform.data_api import DataApi
from capstone_platform.named_queries import load_queries
from claims_handling.adapters.postgres import (
    QUERIES,
    PostgresClaims,
    PostgresSettlementSheets,
)
from claims_handling.application import ClaimId, Unavailable, UpstreamFailed
from claims_handling.domain import BLANK_FACTS, ClaimNumber, Replacement, SheetContents

from .builders import (
    ADJUSTER,
    NOON,
    extraction,
    new_claim,
    new_claim_by_upload,
    receipt,
    review,
    token,
    upload_of,
)


class _FailingRdsData:
    """Answers every call with one AWS error, which Floci can't be made to do."""

    def __init__(self, code: str) -> None:
        self._error = ClientError(
            {
                "Error": {"Code": code, "Message": "planted detail"},
                "ResponseMetadata": {"HTTPStatusCode": 400},
            },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
            "ExecuteStatement",
        )

    def execute_statement(self, **_: object) -> None:
        raise self._error

    def begin_transaction(self, **_: object) -> None:
        raise self._error


@pytest.mark.parametrize(
    ("code", "category"),
    [
        ("DatabaseResumingException", Unavailable),
        ("ThrottlingException", Unavailable),
        ("BadRequestException", UpstreamFailed),
    ],
)
async def test_a_database_failure_says_whether_to_ask_again(
    code: str, category: type[Exception]
) -> None:
    """A cluster waking from 0 ACU is worth a retry; a refused statement is not."""
    database = DataApi(
        client=_FailingRdsData(code),  # ty: ignore[invalid-argument-type] -- only the calls it makes (expires 2027-12-31)
        cluster_arn="c",
        secret_arn="s",  # noqa: S106 -- no secret (expires 2027-12-31)
        database="d",
        limit=asyncio.Semaphore(1),
    )
    queries = load_queries(QUERIES)
    claims = PostgresClaims(database=database, queries=queries)
    sheets = PostgresSettlementSheets(database=database, queries=queries)

    claim = new_claim_by_upload()
    upload = upload_of(claim.numbered(ClaimNumber(year=2026, sequence=1)))

    for call in (
        claims.open(new_claim()),
        claims.get(ClaimId(new_claim().id)),
        claims.assigned_to(ADJUSTER, before=None, limit=1),
        claims.field_values(claim.id),
        claims.receive(receipt(upload)),
        claims.record(extraction(upload), task_token=token("t")),
        claims.replace_upload(Replacement(upload=upload, at=NOON)),
        claims.unfinished_runs(claim.id),
        claims.finish_review(review(claim.id, upload_id=upload.id)),
        claims.forget_task_token(claim.id, task_token=token("t")),
        claims.reviewed_fields(claim.id),
        claims.opened_before(NOON, adjuster=ADJUSTER),
        claims.remove(claim.id, adjuster=ADJUSTER, opened_before=NOON),
        sheets.get(claim.id),
        sheets.replace(
            claim.id,
            SheetContents(items=(), facts=BLANK_FACTS),
            seen_revision=0,
            at=NOON,
        ),
    ):
        with pytest.raises(category) as caught:
            await call
        assert "planted" not in str(caught.value)
