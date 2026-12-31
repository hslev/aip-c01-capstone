"""The one place that wires: settings in, what the functions do out."""

from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING

import boto3

from capstone_platform.data_api import wait_until_awake
from capstone_platform.migrations import apply_migrations, load_migrations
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
from claims_handling.adapters.knowledge_base import (
    IndexTarget,
    KnowledgeBasePolicyIndex,
    KnowledgeBasePolicySearch,
    Patience,
    connect_to_ingestion,
    connect_to_retrieval,
)
from claims_handling.adapters.policy import passage_files
from claims_handling.adapters.postgres import (
    MIGRATIONS,
    QUERIES,
    DatabaseAddress,
    PostgresClaims,
    connect,
    connect_to_secrets,
    set_policy_index_password,
)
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
    from collections.abc import Awaitable, Callable, Coroutine
    from typing import Any

    from claims_handling.application import PolicySearch
    from claims_handling_pipeline.settings import PolicyIndexSettings, Settings

type Migration = Callable[[], Coroutine[Any, Any, list[str]]]

# Above the Data API's own 45 s limit on one statement.
_MIGRATION_TIMEOUT_S = 60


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


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyIndex:
    """What the functions around the Policy's search index do."""

    search: PolicySearch
    replace_passages: Callable[[], Awaitable[int]]


def compose(settings: Settings) -> UseCases:
    """Build every client and use case once per cold start."""
    session = boto3.session.Session(region_name=settings.region)
    s3 = connect_to_s3(session)
    extractor = BdaExtractor(
        client=connect_to_data_automation(session),
        s3=s3,
        bucket=settings.intake_bucket,
        project_arn=settings.data_automation_project_arn,
        profile_arn=settings.data_automation_profile_arn,
    )
    database = connect(session, _address(settings), concurrency=settings.concurrency)
    claims = PostgresClaims(database=database, queries=load_queries(QUERIES))
    clock = SystemClock()
    counters = IngestCounters(metrics)
    step_functions = connect_to_step_functions(session)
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
            detector=ComprehendPiiDetector(client=connect_to_comprehend(session)),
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
                client=connect_to_event_bus(session),
                trace_header=trace_header,
            ),
        ),
        sweep_test_claims=SweepTestClaims(
            staff=CognitoStaffUsers(
                client=connect_to_cognito(session),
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


def compose_policy_index(settings: PolicyIndexSettings) -> PolicyIndex:
    """Build the search and the indexing, with no way to a Claim."""
    session = boto3.session.Session(region_name=settings.region)
    database = connect(
        session,
        DatabaseAddress(
            cluster_arn=settings.database_cluster_arn,
            secret_arn=settings.policy_index_secret_arn,
            name=settings.database_name,
        ),
        concurrency=settings.concurrency,
    )
    index = KnowledgeBasePolicyIndex(
        client=connect_to_ingestion(session),
        s3=connect_to_s3(session),
        database=database,
        target=IndexTarget(
            bucket=settings.agent_bucket,
            knowledge_base_id=settings.knowledge_base_id,
            data_source_id=settings.data_source_id,
        ),
        patience=Patience(timeout_s=settings.index_timeout_s, pause_s=5),
    )
    return PolicyIndex(
        search=KnowledgeBasePolicySearch(
            client=connect_to_retrieval(session),
            database=database,
            knowledge_base_id=settings.knowledge_base_id,
            reranker_arn=settings.reranker_arn,
            patience=Patience(timeout_s=settings.search_wake_timeout_s, pause_s=2),
        ),
        replace_passages=lambda: index.replace(passage_files()),
    )


def compose_migration(settings: Settings) -> Migration:
    """Build what the migrator needs, and no client that its role can't use.

    What it returns applies the missing migrations, sets the password of the search
    index's user, and names the files it applied.
    """
    session = boto3.session.Session(region_name=settings.region)
    secrets = connect_to_secrets(session)
    database = connect(
        session,
        _address(settings),
        concurrency=settings.concurrency,
        read_timeout_s=_MIGRATION_TIMEOUT_S,
    )

    async def migrate() -> list[str]:
        migrations = load_migrations(MIGRATIONS)
        await wait_until_awake(database, timeout_s=settings.wake_timeout_s)
        applied = await apply_migrations(
            database, migrations, now=lambda: datetime.now(UTC)
        )
        await set_policy_index_password(
            database, secrets, secret_arn=settings.policy_index_secret_arn
        )
        return applied

    return migrate


def _address(settings: Settings) -> DatabaseAddress:
    return DatabaseAddress(
        cluster_arn=settings.database_cluster_arn,
        secret_arn=settings.database_secret_arn,
        name=settings.database_name,
    )
