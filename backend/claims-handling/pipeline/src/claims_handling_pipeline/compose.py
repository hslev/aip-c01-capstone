"""The one composition root: settings in, the wired use cases out."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from capstone_platform.named_queries import load_queries
from claims_handling.adapters import SystemClock
from claims_handling.adapters.bda import BdaExtractor, connect_to_data_automation
from claims_handling.adapters.postgres import QUERIES, PostgresClaims, connect
from claims_handling.adapters.s3 import S3Documents, connect_to_s3
from claims_handling.application import (
    CheckExtraction,
    ReceiveUpload,
    RecordExtraction,
    StartExtraction,
)
from claims_handling_pipeline.pages import PdfPages

if TYPE_CHECKING:
    from claims_handling_pipeline.settings import Settings


@dataclass(frozen=True, slots=True, kw_only=True)
class UseCases:
    """What the steps of the document pipeline do."""

    receive_upload: ReceiveUpload
    start_extraction: StartExtraction
    check_extraction: CheckExtraction
    record_extraction: RecordExtraction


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
    claims = PostgresClaims(
        database=connect(
            cluster_arn=settings.database_cluster_arn,
            secret_arn=settings.database_secret_arn,
            database=settings.database_name,
            concurrency=settings.concurrency,
        ),
        queries=load_queries(QUERIES),
    )
    clock = SystemClock()
    return UseCases(
        receive_upload=ReceiveUpload(claims=claims, clock=clock),
        start_extraction=StartExtraction(
            documents=S3Documents(client=s3, bucket=settings.intake_bucket),
            pages=PdfPages(),
            extractor=extractor,
            page_limit=settings.page_limit,
        ),
        check_extraction=CheckExtraction(extractor=extractor),
        record_extraction=RecordExtraction(
            claims=claims, extractor=extractor, clock=clock
        ),
    )
