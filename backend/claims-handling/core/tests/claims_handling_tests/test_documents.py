"""Reading uploaded documents from the versioned intake bucket."""

import uuid
from typing import TYPE_CHECKING

import boto3
import pytest

from claims_handling.adapters.s3 import S3Documents
from claims_handling.application import (
    ClaimId,
    DocumentNotFoundError,
    Upload,
    UploadId,
)

if TYPE_CHECKING:
    from types_boto3_s3 import S3Client

BUCKET = "intake"


@pytest.fixture
def s3(moto: str) -> S3Client:  # noqa: ARG001 -- points boto3 at moto (expires 2027-12-31)
    """An empty bucket that keeps versions, as the stack makes it."""
    client = boto3.session.Session().client("s3", region_name="us-east-1")
    client.create_bucket(Bucket=BUCKET)
    client.put_bucket_versioning(
        Bucket=BUCKET, VersioningConfiguration={"Status": "Enabled"}
    )
    return client


async def test_a_second_upload_to_a_key_is_told_from_the_first(s3: S3Client) -> None:
    """A grant can be used again for a quarter of an hour."""
    upload = Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))
    documents = S3Documents(client=s3, bucket=BUCKET)
    first = s3.put_object(Bucket=BUCKET, Key=upload.key, Body=b"%PDF-1")["VersionId"]

    assert await documents.newest_version(upload) == first
    second = s3.put_object(Bucket=BUCKET, Key=upload.key, Body=b"%PDF-2")["VersionId"]

    assert await documents.newest_version(upload) == second
    assert await documents.read(upload, version_id=first) == b"%PDF-1"


async def test_a_document_that_is_gone_is_not_found(s3: S3Client) -> None:
    """A sweep may delete it while its run goes on."""
    upload = Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))
    documents = S3Documents(client=s3, bucket=BUCKET)

    with pytest.raises(DocumentNotFoundError):
        await documents.newest_version(upload)
    with pytest.raises(DocumentNotFoundError):
        await documents.read(upload, version_id="null")
