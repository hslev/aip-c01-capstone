"""The API over in-memory Claims, with a real idempotency table on moto."""

import io
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
import pytest
from aws_lambda_powertools.utilities.idempotency import DynamoDBPersistenceLayer

from capstone_platform import HandlerRunner
from claims_handling.adapters import (
    InMemoryClaims,
    InMemoryDocumentLinks,
    InMemoryMetrics,
    InMemoryReviewSignals,
    InMemorySettlementSheets,
    SystemClock,
    Uuid7Ids,
)
from claims_handling.adapters.s3 import S3UploadGrants, connect_to_s3
from claims_handling.application import (
    AttachProofOfLoss,
    GetClaim,
    GetClaimDetail,
    GetSettlementSheet,
    GrantUpload,
    ListClaims,
    OpenClaim,
    ReplaceSettlementSheet,
    SubmitReview,
)
from claims_handling_api.app import UseCases, create_app
from claims_handling_api.create_once import CreateOnce
from claims_handling_api.handler import ApiHandler

if TYPE_CHECKING:
    from collections.abc import Generator

    from types_boto3_dynamodb import DynamoDBClient

TABLE = "idempotency"


@dataclass(frozen=True, slots=True, kw_only=True)
class Api:
    """The API under test, with what it stands on."""

    handler: ApiHandler
    claims: InMemoryClaims
    signals: InMemoryReviewSignals
    metrics: InMemoryMetrics
    dynamodb: DynamoDBClient


@pytest.fixture
def api(moto: str) -> Generator[Api]:
    """An API without Claims."""
    dynamodb = boto3.session.Session().client("dynamodb", endpoint_url=moto)
    dynamodb.create_table(
        TableName=TABLE,
        AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        BillingMode="PAY_PER_REQUEST",
    )
    claims, signals = InMemoryClaims(), InMemoryReviewSignals()
    sheets = InMemorySettlementSheets(claims)
    metrics = InMemoryMetrics()
    runner = HandlerRunner(max_workers=1)
    app = create_app(
        use_cases=UseCases(
            open_claim=OpenClaim(claims=claims, clock=SystemClock(), ids=Uuid7Ids()),
            grant_upload=GrantUpload(
                grants=S3UploadGrants(
                    client=connect_to_s3(
                        boto3.session.Session(region_name="us-east-1")
                    ),
                    bucket="intake",
                ),
                clock=SystemClock(),
            ),
            get_claim=GetClaim(claims=claims),
            get_claim_detail=GetClaimDetail(
                claims=claims, links=InMemoryDocumentLinks(), clock=SystemClock()
            ),
            list_claims=ListClaims(claims=claims),
            submit_review=SubmitReview(
                claims=claims, signals=signals, metrics=metrics, clock=SystemClock()
            ),
            attach_proof_of_loss=AttachProofOfLoss(
                claims=claims,
                signals=signals,
                metrics=metrics,
                clock=SystemClock(),
                ids=Uuid7Ids(),
            ),
            get_settlement_sheet=GetSettlementSheet(claims=claims, sheets=sheets),
            replace_settlement_sheet=ReplaceSettlementSheet(
                claims=claims, sheets=sheets, clock=SystemClock()
            ),
        ),
        create_once=CreateOnce(
            store=DynamoDBPersistenceLayer(table_name=TABLE, boto3_client=dynamodb)
        ),
        runner=runner,
    )
    yield Api(
        handler=ApiHandler(build=lambda: app),
        claims=claims,
        signals=signals,
        metrics=metrics,
        dynamodb=dynamodb,
    )
    runner.close()


@pytest.fixture
def logs(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    """What the Lambda's own log handler writes; pytest adds others beside it."""
    (ours,) = [
        handler
        for handler in logging.getLogger().handlers
        if type(handler) is logging.StreamHandler
    ]
    written = io.StringIO()
    monkeypatch.setattr(ours, "stream", written)
    return written
