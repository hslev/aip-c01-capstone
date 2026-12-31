"""The one composition root: settings in, the wired resolver out."""

from typing import TYPE_CHECKING

import boto3
from aws_lambda_powertools.utilities.idempotency import DynamoDBPersistenceLayer

from capstone_platform import HandlerRunner
from capstone_platform.named_queries import load_queries
from claims_handling.adapters import IngestCounters, SystemClock, Uuid7Ids
from claims_handling.adapters.connections import connect_to_dynamodb
from claims_handling.adapters.postgres import (
    QUERIES,
    DatabaseAddress,
    PostgresClaims,
    PostgresSettlementSheets,
    connect,
)
from claims_handling.adapters.s3 import S3DocumentLinks, S3UploadGrants, connect_to_s3
from claims_handling.adapters.step_functions import (
    StepFunctionsReviewSignals,
    connect_to_step_functions,
)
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
from claims_handling_api.telemetry import metrics

if TYPE_CHECKING:
    from aws_lambda_powertools.event_handler import APIGatewayRestResolver

    from claims_handling_api.settings import Settings


def compose(settings: Settings) -> APIGatewayRestResolver:
    """Build every client and use case once per cold start."""
    session = boto3.session.Session(region_name=settings.region)
    database = connect(
        session,
        DatabaseAddress(
            cluster_arn=settings.database_cluster_arn,
            secret_arn=settings.database_secret_arn,
            name=settings.database_name,
        ),
        concurrency=settings.concurrency,
    )
    queries = load_queries(QUERIES)
    claims = PostgresClaims(database=database, queries=queries)
    sheets = PostgresSettlementSheets(database=database, queries=queries)
    idempotency_table = DynamoDBPersistenceLayer(
        table_name=settings.idempotency_table,
        boto3_client=connect_to_dynamodb(session),
    )
    clock, counters = SystemClock(), IngestCounters(metrics)
    signals = StepFunctionsReviewSignals(client=connect_to_step_functions(session))
    s3 = connect_to_s3(session)
    return create_app(
        use_cases=UseCases(
            open_claim=OpenClaim(claims=claims, clock=clock, ids=Uuid7Ids()),
            grant_upload=GrantUpload(
                grants=S3UploadGrants(client=s3, bucket=settings.intake_bucket),
                clock=clock,
            ),
            get_claim=GetClaim(claims=claims),
            get_claim_detail=GetClaimDetail(
                claims=claims,
                links=S3DocumentLinks(client=s3, bucket=settings.intake_bucket),
                clock=clock,
            ),
            list_claims=ListClaims(claims=claims),
            submit_review=SubmitReview(
                claims=claims,
                signals=signals,
                metrics=counters,
                clock=clock,
            ),
            attach_proof_of_loss=AttachProofOfLoss(
                claims=claims,
                signals=signals,
                metrics=counters,
                clock=clock,
                ids=Uuid7Ids(),
            ),
            get_settlement_sheet=GetSettlementSheet(claims=claims, sheets=sheets),
            replace_settlement_sheet=ReplaceSettlementSheet(
                claims=claims, sheets=sheets, clock=clock
            ),
        ),
        create_once=CreateOnce(store=idempotency_table),
        runner=HandlerRunner(max_workers=settings.concurrency),
    )
