"""The one composition root: settings in, the wired use cases out."""

from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from capstone_platform.data_api import wait_until_awake
from capstone_platform.named_queries import load_queries
from capstone_platform.tracing import trace_header
from claims_handling.adapters import IngestCounters, SystemClock
from claims_handling.adapters.bda import BdaExtractor, connect_to_data_automation
from claims_handling.adapters.claim_events import (
    EventBridgeClaimEvents,
    connect_to_event_bus,
)
from claims_handling.adapters.cognito import CognitoStaffUsers, connect_to_cognito
from claims_handling.adapters.comprehend import (
    ComprehendPiiDetector,
    connect_to_comprehend,
)
from claims_handling.adapters.postgres import QUERIES, PostgresClaims, connect
from claims_handling.adapters.s3 import (
    S3ClaimFiles,
    S3Documents,
    S3RedactedCopies,
    connect_to_s3,
)
from claims_handling.adapters.step_functions import (
    StepFunctionsPipelineRuns,
    StepFunctionsReviewSignals,
    connect_to_step_functions,
)
from claims_handling.application import (
    AnnounceState,
    CheckExtraction,
    ReceiveUpload,
    RecordExtraction,
    RecordFailedExtraction,
    RedactDocument,
    StartExtraction,
    SweepTestClaims,
)
from claims_handling_pipeline.pages import PdfPages
from claims_handling_pipeline.telemetry import metrics

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from claims_handling_pipeline.settings import Settings


@dataclass(frozen=True, slots=True, kw_only=True)
class UseCases:
    """What the steps of the document pipeline and the sweeper do."""

    receive_upload: ReceiveUpload
    start_extraction: StartExtraction
    check_extraction: CheckExtraction
    redact_document: RedactDocument
    record_extraction: RecordExtraction
    record_failed_extraction: RecordFailedExtraction
    announce_state: AnnounceState
    sweep_test_claims: SweepTestClaims
    wake_database: Callable[[], Awaitable[None]]


def compose(settings: Settings) -> UseCases:
    """Build every client and use case once per cold start."""
    s3 = connect_to_s3(region=settings.region)
    extractor = BdaExtractor(
        client=connect_to_data_automation(region=settings.region),
        s3=s3,
        bucket=settings.intake_bucket,
        project_arn=settings.data_automation_project_arn,
        profile_arn=settings.data_automation_profile_arn,
    )
    database = connect(
        cluster_arn=settings.database_cluster_arn,
        secret_arn=settings.database_secret_arn,
        database=settings.database_name,
        concurrency=settings.concurrency,
    )
    claims = PostgresClaims(database=database, queries=load_queries(QUERIES))
    clock = SystemClock()
    counters = IngestCounters(metrics)
    step_functions = connect_to_step_functions(region=settings.region)
    signals = StepFunctionsReviewSignals(client=step_functions)
    return UseCases(
        receive_upload=ReceiveUpload(claims=claims, clock=clock),
        start_extraction=StartExtraction(
            documents=S3Documents(client=s3, bucket=settings.intake_bucket),
            pages=PdfPages(),
            extractor=extractor,
            page_limit=settings.page_limit,
        ),
        check_extraction=CheckExtraction(extractor=extractor),
        redact_document=RedactDocument(
            texts=extractor,
            detector=ComprehendPiiDetector(
                client=connect_to_comprehend(region=settings.region)
            ),
            copies=S3RedactedCopies(client=s3, bucket=settings.intake_bucket),
        ),
        record_extraction=RecordExtraction(
            claims=claims,
            extractor=extractor,
            signals=signals,
            metrics=counters,
            clock=clock,
        ),
        record_failed_extraction=RecordFailedExtraction(
            claims=claims, signals=signals, metrics=counters, clock=clock
        ),
        announce_state=AnnounceState(
            claims=claims,
            events=EventBridgeClaimEvents(
                client=connect_to_event_bus(region=settings.region),
                trace_header=trace_header,
            ),
        ),
        sweep_test_claims=SweepTestClaims(
            staff=CognitoStaffUsers(
                client=connect_to_cognito(region=settings.region),
                user_pool_id=settings.user_pool_id,
            ),
            claims=claims,
            files=S3ClaimFiles(client=s3, bucket=settings.intake_bucket),
            runs=StepFunctionsPipelineRuns(client=step_functions),
            clock=clock,
        ),
        wake_database=partial(
            wait_until_awake, database, timeout_s=settings.wake_timeout_s
        ),
    )
