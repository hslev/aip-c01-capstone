"""Finding personal details with Comprehend, and storing Redacted Copies.

``FakeService`` answers for Comprehend over HTTP; S3 is moto's. Its good answer comes
from ``tests/bda_recorded``: what the real one said to the text beside it.
"""

import json
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

import boto3
import pytest

from claims_handling.adapters.comprehend import (
    ComprehendPiiDetector,
    connect_to_comprehend,
)
from claims_handling.adapters.s3 import S3RedactedCopies, connect_to_s3
from claims_handling.application import (
    ClaimId,
    DocumentsFailedError,
    PiiDetectorFailedError,
    PiiDetectorUnavailableError,
    Upload,
    UploadId,
)
from claims_handling.domain import PiiSpan, mask_pii

from .fake_service import FakeService

if TYPE_CHECKING:
    from collections.abc import Generator

RECORDED = Path(__file__).parents[1] / "bda_recorded"
RECORD = (
    Path(__file__).parents[4]
    / "tooling/evals/golden/proof-of-loss/pol-001/source-record.json"
)


@pytest.fixture
def comprehend(
    moto: str,  # noqa: ARG001 -- dummy credentials, and time to build a client (expires 2027-12-31)
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[FakeService]:
    """The stand-in for the service, reached as botocore itself allows."""
    fake = FakeService()
    monkeypatch.setenv("AWS_ENDPOINT_URL_COMPREHEND", fake.url)
    yield fake
    fake.stop()


@pytest.fixture
def detector(comprehend: FakeService) -> ComprehendPiiDetector:  # noqa: ARG001 -- the client reads its address when it is built (expires 2027-12-31)
    """The adapter under test."""
    return ComprehendPiiDetector(
        client=connect_to_comprehend(boto3.session.Session(region_name="us-east-1"))
    )


def _entity(kind: str, start: int, end: int) -> dict[str, Any]:
    return {"Type": kind, "BeginOffset": start, "EndOffset": end, "Score": 0.99}


async def test_one_call_leaves_nothing_of_the_known_document(
    detector: ComprehendPiiDetector, comprehend: FakeService
) -> None:
    """With the real services' answers, no labelled value can still be read."""
    text = json.loads((RECORDED / "standard_output.json").read_text())["pages"][0][
        "representation"
    ]["markdown"]
    comprehend.answer = json.loads((RECORDED / "detect_pii_entities.json").read_text())

    redacted = mask_pii(text, await detector.detect(text))

    assert comprehend.requests == [{"Text": text, "LanguageCode": "en"}]
    fields = json.loads(RECORD.read_text())["fields"].values()
    labelled = [field["printed"] for field in fields if field["pii"] is not None]
    assert [value for value in labelled if value in text] == labelled
    assert [value for value in labelled if value in redacted.text] == []
    assert "**DATE OF LOSS:** 09/26/2024" in redacted.text
    # Comprehend takes the end of the bold label for a part of the address.
    assert "**PROPERTY ADDRESS:*[ADDRESS]\n" in redacted.text
    assert redacted.counts == {
        "NAME": 2,
        "ADDRESS": 4,
        "PHONE": 1,
        "EMAIL": 2,
        "POLICY_NUMBER": 1,
    }


async def test_a_character_outside_the_basic_plane_moves_no_offset(
    detector: ComprehendPiiDetector, comprehend: FakeService
) -> None:
    """AWS doesn't say if it counts one as one or as two, so it never sees any."""
    comprehend.answer = {"Entities": [_entity("NAME", 2, 5)]}

    found = await detector.detect("\N{WATER WAVE} Ann")

    assert found == (PiiSpan(kind="NAME", start=2, end=5),)
    assert comprehend.requests[0]["Text"] == "\N{REPLACEMENT CHARACTER} Ann"


@pytest.mark.parametrize(
    "answer",
    [
        {"Entities": [_entity("NAME", 2, 9)]},
        {"Entities": [_entity("NAME", 3, 3)]},
        {"Entities": [_entity("NAME", -1, 2)]},
        {"Entities": [{"Type": "NAME"}]},
        {},
    ],
)
async def test_an_answer_that_does_not_fit_the_text_is_a_failure(
    detector: ComprehendPiiDetector, comprehend: FakeService, answer: dict[str, Any]
) -> None:
    """Masking the wrong place would leave the right one readable."""
    comprehend.answer = answer

    with pytest.raises(PiiDetectorFailedError):
        await detector.detect("Ann Lee")


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "ThrottlingException", PiiDetectorUnavailableError),
        (500, "InternalServerException", PiiDetectorUnavailableError),
        (400, "TextSizeLimitExceededException", PiiDetectorFailedError),
        (400, "AccessDeniedException", PiiDetectorFailedError),
    ],
)
async def test_a_refusal_says_whether_to_ask_again(
    detector: ComprehendPiiDetector,
    comprehend: FakeService,
    status: int,
    code: str,
    error: type[Exception],
) -> None:
    """And never repeats the service's own words, which may quote the text."""
    comprehend.status = status
    comprehend.answer = {"__type": code, "message": "planted"}

    with pytest.raises(error) as caught:
        await detector.detect("Ann Lee")

    assert "planted" not in str(caught.value)


async def test_an_unreachable_service_may_be_back_soon(
    detector: ComprehendPiiDetector, comprehend: FakeService
) -> None:
    """No answer at all is an outage too."""
    comprehend.stop()

    with pytest.raises(PiiDetectorUnavailableError):
        await detector.detect("Ann Lee")


async def test_a_redacted_copy_is_stored_under_its_uploads_own_key(moto: str) -> None:  # noqa: ARG001 -- points boto3 at moto (expires 2027-12-31)
    """Beside the documents, where the sweeper finds it by the Claim's id."""
    s3 = boto3.session.Session().client("s3")
    s3.create_bucket(Bucket="intake")
    upload = Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))
    copies = S3RedactedCopies(
        client=connect_to_s3(boto3.session.Session(region_name="us-east-1")),
        bucket="intake",
    )

    key = await copies.store(upload, "Señora [NAME]")

    stored = s3.get_object(Bucket="intake", Key=key)
    assert key == f"redacted/{upload.claim_id}/{upload.id}.txt"
    assert stored["Body"].read().decode() == "Señora [NAME]"
    assert stored["ContentType"] == "text/plain; charset=utf-8"


async def test_a_copy_that_cannot_be_stored_is_a_failure(moto: str) -> None:  # noqa: ARG001 -- points boto3 at moto (expires 2027-12-31)
    """A missing bucket or right won't come back by itself."""
    upload = Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))
    copies = S3RedactedCopies(
        client=connect_to_s3(boto3.session.Session(region_name="us-east-1")),
        bucket="gone",
    )

    with pytest.raises(DocumentsFailedError):
        await copies.store(upload, "[NAME]")
