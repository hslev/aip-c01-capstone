"""Deleting a Claim's files from the versioned intake bucket."""

import uuid
from typing import TYPE_CHECKING

import boto3
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from claims_handling.adapters.s3 import S3ClaimFiles
from claims_handling.application import ClaimId, Unavailable, UpstreamFailed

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


def _versions(s3: S3Client) -> set[str]:
    listed = s3.list_object_versions(Bucket=BUCKET)
    return {
        entry.get("Key", "")
        for entry in [*listed.get("Versions", []), *listed.get("DeleteMarkers", [])]
    }


async def test_every_version_of_the_claims_files_goes_and_nothing_else(
    s3: S3Client,
) -> None:
    """A delete that only adds a marker would keep the document readable."""
    claim, other = ClaimId(uuid.uuid7()), ClaimId(uuid.uuid7())
    of_the_claim = [
        f"claims/{claim}/proof-of-loss/a.pdf",
        f"extraction/{claim}/a/job_metadata.json",
        f"redacted/{claim}/a.json",
    ]
    others = {
        f"claims/{other}/proof-of-loss/a.pdf",
        f"extraction/{other}/{claim}/result.json",
        f"redacted/{claim}-not/a.json",
        f"elsewhere/{claim}/a",
    }
    for key in [*of_the_claim, of_the_claim[0], *others]:
        s3.put_object(Bucket=BUCKET, Key=key, Body=b"%PDF-")
    s3.delete_object(Bucket=BUCKET, Key=of_the_claim[1])

    files = S3ClaimFiles(client=s3, bucket=BUCKET)
    await files.delete(claim)
    await files.delete(claim)

    assert _versions(s3) == others


class _RefusesOneKey:
    """S3 answers 200 and lists the keys it kept; moto never does."""

    def __init__(self, client: S3Client) -> None:
        self._client = client

    def __getattr__(self, name: str) -> object:
        return getattr(self._client, name)

    def delete_objects(self, **_: object) -> dict[str, object]:
        return {"Errors": [{"Key": "planted-key", "Code": "AccessDenied"}]}


async def test_a_file_that_s3_kept_is_a_failure(s3: S3Client) -> None:
    """The Claim's row must stay, or nobody would look for the file again."""
    claim = ClaimId(uuid.uuid7())
    s3.put_object(Bucket=BUCKET, Key=f"claims/{claim}/a", Body=b"%PDF-")
    files = S3ClaimFiles(
        client=_RefusesOneKey(s3),  # ty: ignore[invalid-argument-type] -- the client but for one call (expires 2027-12-31)
        bucket=BUCKET,
    )

    with pytest.raises(UpstreamFailed) as caught:
        await files.delete(claim)
    assert "planted" not in str(caught.value)


class _FailingS3:
    def __init__(self, error: Exception) -> None:
        self._error = error

    def get_paginator(self, _name: str) -> object:
        raise self._error


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (EndpointConnectionError(endpoint_url="s3"), Unavailable),
        (
            ClientError(
                {
                    "Error": {"Code": "SlowDown"},
                    "ResponseMetadata": {"HTTPStatusCode": 503},
                },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
                "ListObjectVersions",
            ),
            Unavailable,
        ),
        (
            ClientError(
                {
                    "Error": {"Code": "AccessDenied"},
                    "ResponseMetadata": {"HTTPStatusCode": 403},
                },  # ty: ignore[invalid-argument-type] -- a real response has more metadata nobody reads (expires 2027-12-31)
                "ListObjectVersions",
            ),
            UpstreamFailed,
        ),
    ],
)
async def test_an_s3_failure_says_whether_to_ask_again(
    error: Exception, category: type[Exception]
) -> None:
    """Missing rights must not look like an empty bucket."""
    files = S3ClaimFiles(
        client=_FailingS3(error),  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)
        bucket=BUCKET,
    )

    with pytest.raises(category):
        await files.delete(ClaimId(uuid.uuid7()))
