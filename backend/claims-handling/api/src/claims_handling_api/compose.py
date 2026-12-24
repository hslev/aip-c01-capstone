"""The one composition root: settings in, the wired resolver out."""

from typing import TYPE_CHECKING

import boto3
from aws_lambda_powertools.utilities.idempotency import DynamoDBPersistenceLayer
from botocore.config import Config

from capstone_platform import HandlerRunner
from capstone_platform.named_queries import load_queries
from claims_handling.adapters import IngestCounters, SystemClock, Uuid7Ids
from claims_handling.adapters.postgres import QUERIES, PostgresClaims, connect
from claims_handling.adapters.s3 import S3DocumentLinks, S3UploadGrants, connect_to_s3
from claims_handling.adapters.step_functions import (
    StepFunctionsReviewSignals,
    connect_to_step_functions,
)
from claims_handling.application import (
    AttachProofOfLoss,
    GetClaim,
    GetClaimDetail,
    GrantUpload,
    ListClaims,
    OpenClaim,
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
    claims = PostgresClaims(
        database=connect(
            cluster_arn=settings.database_cluster_arn,
            secret_arn=settings.database_secret_arn,
            database=settings.database_name,
            concurrency=settings.concurrency,
        ),
        queries=load_queries(QUERIES),
    )
    idempotency_table = DynamoDBPersistenceLayer(
        table_name=settings.idempotency_table,
        boto3_client=boto3.session.Session().client(
            "dynamodb",
            config=Config(
                connect_timeout=1,
                read_timeout=2,
                retries={"mode": "standard", "total_max_attempts": 3},
            ),
        ),
    )
    clock, counters = SystemClock(), IngestCounters(metrics)
    signals = StepFunctionsReviewSignals(
        client=connect_to_step_functions(region=settings.region)
    )
    s3 = connect_to_s3(region=settings.region)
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
        ),
        create_once=CreateOnce(store=idempotency_table),
        runner=HandlerRunner(max_workers=settings.concurrency),
    )
