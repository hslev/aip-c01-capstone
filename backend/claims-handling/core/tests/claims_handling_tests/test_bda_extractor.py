"""Bedrock Data Automation as the ``Extractor``, over HTTP to a stand-in.

No emulator has BDA, so ``FakeService`` answers in the documented shape. The
result files in ``tests/bda_recorded`` come from a real job. S3 is moto's.
"""

import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

import boto3
import pytest

from claims_handling.adapters.bda import BdaExtractor, connect_to_data_automation
from claims_handling.adapters.s3 import S3Documents, connect_to_s3
from claims_handling.application import (
    ClaimId,
    DocumentNotFoundError,
    ExtractionInterruptedError,
    ExtractionRefusedError,
    ExtractorFailedError,
    ExtractorUnavailableError,
    FinishedJob,
    UnreadableResultsError,
    Upload,
    UploadId,
)
from claims_handling.domain import Box, FieldKey, NotAProofOfLossError

from .fake_service import FakeService

if TYPE_CHECKING:
    from collections.abc import Generator

    from types_boto3_s3 import S3Client

RECORDED = Path(__file__).parents[1] / "bda_recorded"
RECORD = (
    Path(__file__).parents[4]
    / "tooling/evals/golden/proof-of-loss/pol-001/source-record.json"
)
JOB = "arn:aws:bedrock:us-east-1:000000000000:data-automation-invocation/job-1"
BUCKET = "intake"
RESULTS = "extraction/claim/upload/job-1/job_metadata.json"


@pytest.fixture
def bda() -> Generator[FakeService]:
    """The stand-in for the service."""
    fake = FakeService()
    yield fake
    fake.stop()


@pytest.fixture
def s3(moto: str) -> S3Client:  # noqa: ARG001 -- points boto3 at moto (expires 2027-12-31)
    """S3 with an empty, versioned intake bucket."""
    client = boto3.session.Session().client("s3")
    client.create_bucket(Bucket=BUCKET)
    client.put_bucket_versioning(
        Bucket=BUCKET, VersioningConfiguration={"Status": "Enabled"}
    )
    return client


@pytest.fixture
def extractor(
    s3: S3Client, bda: FakeService, monkeypatch: pytest.MonkeyPatch
) -> BdaExtractor:
    """The adapter, reaching the stand-in as botocore itself allows."""
    monkeypatch.setenv("AWS_ENDPOINT_URL_BEDROCK_DATA_AUTOMATION_RUNTIME", bda.url)
    return BdaExtractor(
        client=connect_to_data_automation(
            boto3.session.Session(region_name="us-east-1")
        ),
        s3=s3,
        bucket=BUCKET,
        project_arn="arn:project",
        profile_arn="arn:profile",
    )


@pytest.fixture
def upload() -> Upload:
    """Some upload."""
    return Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))


def _store_results(s3: S3Client, **changes: object) -> None:
    metadata = (RECORDED / "job_metadata.json").read_text()
    metadata = metadata.replace("s3://BUCKET/OUTPUT_PREFIX", f"s3://{BUCKET}/out")
    s3.put_object(Bucket=BUCKET, Key=RESULTS, Body=metadata.encode())
    result = json.loads((RECORDED / "result.json").read_text()) | changes
    s3.put_object(
        Bucket=BUCKET,
        Key="out/JOB_ID/0/custom_output/0/result.json",
        Body=json.dumps(result).encode(),
    )


async def test_a_job_reads_the_upload_and_writes_outside_the_claims_prefix(
    extractor: BdaExtractor, bda: FakeService, upload: Upload
) -> None:
    """Output under ``claims/`` would start another run, and pay again."""
    bda.answer = {"invocationArn": JOB}

    job = await extractor.start(upload, attempt=1)

    assert job == JOB
    (request,) = bda.requests
    assert request == {
        "clientToken": f"{upload.id}-1",
        "inputConfiguration": {"s3Uri": f"s3://{BUCKET}/{upload.key}"},
        "outputConfiguration": {
            "s3Uri": f"s3://{BUCKET}/extraction/{upload.claim_id}/{upload.id}"
        },
        "dataAutomationConfiguration": {
            "dataAutomationProjectArn": "arn:project",
            "stage": "LIVE",
        },
        "dataAutomationProfileArn": "arn:profile",
    }


@pytest.mark.parametrize("status", ["Created", "InProgress"])
async def test_a_running_job_has_no_results_yet(
    extractor: BdaExtractor, bda: FakeService, status: str
) -> None:
    """The state machine waits and asks again."""
    bda.answer = {"status": status}

    assert await extractor.check(JOB) is None


async def test_a_finished_job_says_where_its_results_are(
    extractor: BdaExtractor, bda: FakeService
) -> None:
    """A key, not the content: the state machine's history keeps what it gets."""
    bda.answer = {
        "status": "Success",
        "outputConfiguration": {"s3Uri": f"s3://{BUCKET}/{RESULTS}"},
        "jobDurationInSeconds": 37,
    }

    assert await extractor.check(JOB) == FinishedJob(results_key=RESULTS, seconds=37)


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ({"status": "ServiceError"}, ExtractionInterruptedError),
        ({"status": "ClientError"}, ExtractionRefusedError),
        ({"status": "Success"}, UnreadableResultsError),
        (
            {"status": "Success", "outputConfiguration": {"s3Uri": "s3://other/x"}},
            UnreadableResultsError,
        ),
    ],
)
async def test_a_job_that_failed_says_whether_another_one_may_work(
    extractor: BdaExtractor,
    bda: FakeService,
    answer: dict[str, Any],
    error: type[Exception],
) -> None:
    """The state machine starts a new job for the first kind only."""
    bda.answer = answer

    with pytest.raises(error):
        await extractor.check(JOB)


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "ThrottlingException", ExtractorUnavailableError),
        (400, "ServiceQuotaExceededException", ExtractorUnavailableError),
        (500, "InternalServerException", ExtractorUnavailableError),
        (400, "AccessDeniedException", ExtractorFailedError),
        (400, "ValidationException", ExtractorFailedError),
    ],
)
async def test_a_refused_request_is_retried_only_when_that_can_help(
    extractor: BdaExtractor,
    bda: FakeService,
    status: int,
    code: str,
    error: type[Exception],
) -> None:
    """AWS answers a missing right and a busy service with the same HTTP status."""
    bda.status, bda.answer = status, {"__type": code, "message": "planted"}

    with pytest.raises(error) as caught:
        await extractor.check(JOB)

    assert "planted" not in str(caught.value)


async def test_an_unreachable_service_may_be_back_soon(
    s3: S3Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No answer at all is an outage too."""
    monkeypatch.setenv(
        "AWS_ENDPOINT_URL_BEDROCK_DATA_AUTOMATION_RUNTIME", "http://127.0.0.1:9"
    )
    extractor = BdaExtractor(
        client=connect_to_data_automation(
            boto3.session.Session(region_name="us-east-1")
        ),
        s3=s3,
        bucket=BUCKET,
        project_arn="arn:project",
        profile_arn="arn:profile",
    )

    with pytest.raises(ExtractorUnavailableError):
        await extractor.check(JOB)


async def test_every_field_is_read_with_its_confidence_and_place(
    extractor: BdaExtractor, s3: S3Client
) -> None:
    """The document is claimgen's, so what it says is known."""
    _store_results(s3)
    printed = {
        FieldKey(key): field["printed"]
        for key, field in json.loads(RECORD.read_text())["fields"].items()
    }

    readings = await extractor.read(RESULTS)

    # The one field that is judged, not copied.
    assert readings[FieldKey.SIGNATURE_PRESENT].raw == "true"
    copied = {k: r.raw for k, r in readings.items() if k != FieldKey.SIGNATURE_PRESENT}
    del printed[FieldKey.SIGNATURE_PRESENT]
    assert copied == printed
    first = readings[FieldKey.POLICY_NUMBER]
    assert first.confidence == Decimal("0.93359375")
    assert first.boxes == (
        Box(
            page=1,
            left=0.6765416090571196,
            top=0.17681095789459236,
            width=0.08841397947028373,
            height=0.009158905970704734,
        ),
    )


async def test_a_field_bda_could_not_find_has_no_reading(
    extractor: BdaExtractor, s3: S3Client
) -> None:
    """It says so with empty text, or leaves a group out."""
    found = {"email": "", "phone": None, "policy_number": "FL10000001"}
    _store_results(s3, inference_result=found, explainability_info=[{}])

    assert set(await extractor.read(RESULTS)) == {FieldKey.POLICY_NUMBER}


async def test_a_place_off_the_page_is_left_out_and_the_field_stays(
    extractor: BdaExtractor, s3: S3Client
) -> None:
    """The highlight helps a reader; it isn't worth the 21 fields of a document."""
    place = {"left": 0.1, "top": 0.2, "width": 0.3, "height": 0.1}
    geometry = [
        {"page": 1, "boundingBox": place | {"top": -0.01}},
        {"page": 1, "boundingBox": place},
    ]
    _store_results(
        s3,
        inference_result={"email": "a@b.example"},
        explainability_info=[{"email": {"confidence": 0.9, "geometry": geometry}}],
    )

    readings = await extractor.read(RESULTS)

    assert readings[FieldKey.EMAIL].boxes == (
        Box(page=1, left=0.1, top=0.2, width=0.3, height=0.1),
    )


async def test_a_confidence_on_another_scale_is_an_upstream_failure(
    extractor: BdaExtractor, s3: S3Client
) -> None:
    """The service has changed: the caller sent nothing wrong."""
    _store_results(
        s3,
        inference_result={"email": "a@b.example"},
        explainability_info=[{"email": {"confidence": 93.5}}],
    )

    with pytest.raises(UnreadableResultsError):
        await extractor.read(RESULTS)


async def test_a_document_the_blueprint_does_not_fit_is_no_proof_of_loss(
    extractor: BdaExtractor, s3: S3Client
) -> None:
    """The Adjuster uploaded something else."""
    metadata = {
        "output_metadata": [
            {"segment_metadata": [{"custom_output_status": "NO_MATCH"}]}
        ]
    }
    s3.put_object(Bucket=BUCKET, Key=RESULTS, Body=json.dumps(metadata).encode())

    with pytest.raises(NotAProofOfLossError):
        await extractor.read(RESULTS)
    with pytest.raises(NotAProofOfLossError):
        await extractor.read_text(RESULTS)


@pytest.mark.parametrize("is_signed", [False, True])
async def test_a_match_without_any_field_is_no_proof_of_loss_either(
    extractor: BdaExtractor, s3: S3Client, *, is_signed: bool
) -> None:
    """BDA matched an invoice, sure of it, and judged only whether it was signed."""
    found = {
        "email": "",
        "coverage_a": {"deductible": ""},
        "signature_present": is_signed,
    }
    _store_results(
        s3,
        inference_result=found,
        explainability_info=[{"signature_present": {"confidence": 0.926}}],
    )
    page = {"page_index": 0, "representation": {"markdown": "INVOICE"}}
    _store_text(s3, {"pages": [page]})

    with pytest.raises(NotAProofOfLossError):
        await extractor.read(RESULTS)
    # Nor may its text be redacted, which costs money and leaves a copy.
    with pytest.raises(NotAProofOfLossError):
        await extractor.read_text(RESULTS)


@pytest.mark.parametrize("body", [b"not json", b"[]", b"{}"])
async def test_results_of_another_shape_are_an_upstream_failure(
    extractor: BdaExtractor, s3: S3Client, body: bytes
) -> None:
    """A changed service must not look like a blank document."""
    s3.put_object(Bucket=BUCKET, Key=RESULTS, Body=body)

    with pytest.raises(UnreadableResultsError):
        await extractor.read(RESULTS)


def _store_text(s3: S3Client, output: object) -> None:
    s3.put_object(
        Bucket=BUCKET,
        Key="out/JOB_ID/0/standard_output/0/result.json",
        Body=json.dumps(output).encode(),
    )


async def test_the_text_of_every_page_is_read_in_order(
    extractor: BdaExtractor, s3: S3Client
) -> None:
    """The blueprint's output has the fields only, not the words around them."""
    _store_results(s3)
    page = json.loads((RECORDED / "standard_output.json").read_text())["pages"][0]
    second = {"page_index": 1, "representation": {"markdown": "Page two"}}
    _store_text(s3, {"pages": [second, page]})

    text = await extractor.read_text(RESULTS)

    assert text == page["representation"]["markdown"] + "\nPage two"


@pytest.mark.parametrize(
    "output",
    [
        {},
        {"pages": []},
        {"pages": [{"page_index": 0, "representation": {"markdown": " \n"}}]},
        {"pages": [{"page_index": 0, "representation": {"html": "<p>"}}]},
        {"pages": [{"page_index": 0, "representation": {"markdown": None}}]},
    ],
)
async def test_a_document_without_text_is_an_upstream_failure(
    extractor: BdaExtractor, s3: S3Client, output: object
) -> None:
    """An empty Redacted Copy would claim that there was nothing to hide."""
    _store_results(s3)
    _store_text(s3, output)

    with pytest.raises(UnreadableResultsError):
        await extractor.read_text(RESULTS)


async def test_a_document_is_read_in_one_version(s3: S3Client, upload: Upload) -> None:
    """The run checks the bytes its own event was about."""
    old = s3.put_object(Bucket=BUCKET, Key=upload.key, Body=b"old")["VersionId"]
    s3.put_object(Bucket=BUCKET, Key=upload.key, Body=b"new")
    documents = S3Documents(
        client=connect_to_s3(boto3.session.Session(region_name="us-east-1")),
        bucket=BUCKET,
    )

    assert await documents.read(upload, version_id=old) == b"old"


async def test_a_document_that_is_gone_is_not_an_outage(
    s3: S3Client,  # noqa: ARG001 -- makes the bucket (expires 2027-12-31)
    upload: Upload,
) -> None:
    """Waiting won't bring it back."""
    documents = S3Documents(
        client=connect_to_s3(boto3.session.Session(region_name="us-east-1")),
        bucket=BUCKET,
    )

    with pytest.raises(DocumentNotFoundError):
        await documents.read(upload, version_id="null")
