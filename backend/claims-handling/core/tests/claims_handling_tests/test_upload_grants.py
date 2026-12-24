"""An upload grant: what S3 is told to accept."""

import base64
import json
import uuid
from datetime import timedelta
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
from botocore.exceptions import CredentialRetrievalError

from claims_handling.adapters.s3 import (
    S3DocumentLinks,
    S3UploadGrants,
    connect_to_s3,
)
from claims_handling.application import (
    ClaimId,
    DocumentsUnavailableError,
    GrantUpload,
    Upload,
    UploadId,
)

from .builders import NOON, FixedClock

if TYPE_CHECKING:
    from types_boto3_s3 import S3Client


@pytest.fixture
def upload() -> Upload:
    """An upload some Claim waits for."""
    return Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))


@pytest.fixture
def grant_upload(monkeypatch: pytest.MonkeyPatch) -> GrantUpload:
    """The use case on the real signer, which needs no network."""
    # The address is part of the grant, so it must be the real one here.
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)
    monkeypatch.delenv("AWS_CONFIG_FILE", raising=False)
    return GrantUpload(
        grants=S3UploadGrants(
            client=connect_to_s3(boto3.session.Session(region_name="us-east-1")),
            bucket="intake",
        ),
        clock=FixedClock(),
    )


async def test_a_grant_allows_one_pdf_of_at_most_10_mb_under_one_key(
    grant_upload: GrantUpload, upload: Upload
) -> None:
    """S3 enforces the policy; the browser and its user are not to be trusted."""
    grant = await grant_upload(upload)

    policy = json.loads(base64.b64decode(grant.fields["policy"]))
    assert {"bucket": "intake"} in policy["conditions"]
    assert {"key": f"claims/{upload.claim_id}/proof-of-loss/{upload.id}.pdf"} in policy[
        "conditions"
    ]
    assert {"Content-Type": "application/pdf"} in policy["conditions"]
    assert ["content-length-range", 1, 10 * 1024 * 1024] in policy["conditions"]
    assert grant.fields["Content-Type"] == "application/pdf"


async def test_a_grant_lasts_a_quarter_of_an_hour_and_names_the_bucket_address(
    grant_upload: GrantUpload, upload: Upload
) -> None:
    """The page's security policy allows this one address and nothing like it."""
    grant = await grant_upload(upload)

    assert grant.upload_id == upload.id
    assert grant.expires_at == NOON + timedelta(minutes=15)
    assert grant.url == "https://intake.s3.us-east-1.amazonaws.com/"


async def test_a_document_link_reads_one_pdf_for_five_minutes(
    monkeypatch: pytest.MonkeyPatch, upload: Upload
) -> None:
    """Whoever gets hold of it later gets nothing."""
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)
    monkeypatch.delenv("AWS_CONFIG_FILE", raising=False)
    links = S3DocumentLinks(
        client=connect_to_s3(boto3.session.Session(region_name="us-east-1")),
        bucket="intake",
    )

    link = await links.link(upload, version_id="v7", now=NOON)

    address = urlsplit(link.url)
    assert (address.netloc, address.path) == (
        "intake.s3.us-east-1.amazonaws.com",
        f"/{upload.key}",
    )
    query = parse_qs(address.query)
    # Not whatever a second upload with the same grant put there.
    assert query["versionId"] == ["v7"]
    assert query["X-Amz-Expires"] == ["300"]
    assert query["response-content-type"] == ["application/pdf"]
    assert link.expires_at == NOON + timedelta(minutes=5)
    assert link.url not in repr(link)


@pytest.fixture
def client_without_credentials(monkeypatch: pytest.MonkeyPatch) -> S3Client:
    """Signing renews the role's credentials, and this time nobody hands them out."""
    client = connect_to_s3(boto3.session.Session(region_name="us-east-1"))

    def refuse(*_args: object, **_request: object) -> None:
        raise CredentialRetrievalError(provider="container-role", error_msg="timeout")

    monkeypatch.setattr(client, "generate_presigned_post", refuse)
    monkeypatch.setattr(client, "generate_presigned_url", refuse)
    return client


async def test_a_grant_that_cannot_be_signed_now_can_be_asked_for_again(
    client_without_credentials: S3Client, upload: Upload
) -> None:
    """The API answers 503 with it, not the 500 of a bug of its own."""
    grants = S3UploadGrants(client=client_without_credentials, bucket="intake")

    with pytest.raises(DocumentsUnavailableError):
        await grants.grant(upload, now=NOON)


async def test_a_link_that_cannot_be_signed_now_can_be_asked_for_again(
    client_without_credentials: S3Client, upload: Upload
) -> None:
    """The API answers 503 with it, not the 500 of a bug of its own."""
    links = S3DocumentLinks(client=client_without_credentials, bucket="intake")

    with pytest.raises(DocumentsUnavailableError):
        await links.link(upload, version_id="v7", now=NOON)
