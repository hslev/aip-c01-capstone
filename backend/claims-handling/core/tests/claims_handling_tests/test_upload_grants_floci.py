"""An upload grant against a real S3 API, which enforces the signed policy."""

import asyncio
import uuid
from http import HTTPStatus

import boto3
import pytest
import urllib3

from claims_handling.adapters.s3 import S3UploadGrants, connect_to_s3
from claims_handling.application import ClaimId, Upload, UploadId

from .builders import FixedClock

pytestmark = pytest.mark.integration

_PDF = "application/pdf"
_TEN_MB = 10 * 1024 * 1024


@pytest.mark.parametrize(
    ("content_type", "size", "expected"),
    [
        (_PDF, _TEN_MB, HTTPStatus.NO_CONTENT),
        (_PDF, _TEN_MB + 1, HTTPStatus.BAD_REQUEST),
        (_PDF, 0, HTTPStatus.BAD_REQUEST),
        ("image/png", 100, HTTPStatus.FORBIDDEN),
    ],
)
def test_only_a_pdf_of_at_most_10_mb_gets_in(
    floci: str,  # noqa: ARG001 -- points boto3 at Floci (expires 2027-12-31)
    resource_name: str,
    content_type: str,
    size: int,
    expected: HTTPStatus,
) -> None:
    """Refused by S3 itself, so no pipeline run ever starts or costs anything."""
    boto3.session.Session().client("s3").create_bucket(Bucket=resource_name)
    grants = S3UploadGrants(
        client=connect_to_s3(boto3.session.Session(region_name="us-east-1")),
        bucket=resource_name,
    )
    upload = Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))
    grant = asyncio.run(grants.grant(upload, now=FixedClock().now()))

    answer = urllib3.request(
        "POST",
        grant.url,
        fields={
            **grant.fields,
            "Content-Type": content_type,
            "file": ("claim.pdf", b"x" * size, content_type),
        },
    )

    assert answer.status == expected, answer.data
