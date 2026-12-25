"""Upload grants and document links: what S3 is told to accept and to show."""

import base64
import json
import uuid
from abc import ABC, abstractmethod
from datetime import timedelta
from typing import TYPE_CHECKING, override
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
from botocore.exceptions import CredentialRetrievalError

from claims_handling.adapters import InMemoryDocumentLinks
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

    from claims_handling.application import DocumentLinks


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
    """S3 enforces it: whoever gets hold of the link later gets nothing."""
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
    assert query["X-Amz-Expires"] == ["300"]
    assert query["response-content-type"] == ["application/pdf"]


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


class DocumentLinksContract(ABC):
    """What a link to a document promises."""

    @pytest.fixture
    @abstractmethod
    def links(self) -> DocumentLinks:
        """The port."""

    @pytest.fixture
    @abstractmethod
    def unavailable_links(self) -> DocumentLinks:
        """The port while it can't make a link.

        ``DocumentsFailedError`` has no case here: nothing is asked of S3, so nothing
        can be refused.
        """

    async def test_a_link_names_one_version_and_ends_after_five_minutes(
        self, links: DocumentLinks, upload: Upload
    ) -> None:
        """The page asks for a new Claim, and with it a new link, before that."""
        link = await links.link(upload, version_id="v7", now=NOON)

        address = urlsplit(link.url)
        assert address.path.endswith(f"/{upload.key}")
        assert parse_qs(address.query)["versionId"] == ["v7"]
        assert link.expires_at == NOON + timedelta(minutes=5)
        assert link.url not in repr(link)

    async def test_a_link_that_cannot_be_made_now_can_be_asked_for_again(
        self, unavailable_links: DocumentLinks, upload: Upload
    ) -> None:
        """The API answers 503 with it, not the 500 of a bug of its own."""
        with pytest.raises(DocumentsUnavailableError):
            await unavailable_links.link(upload, version_id="v7", now=NOON)


class TestInMemoryDocumentLinks(DocumentLinksContract):
    """The fake of the Review's tests."""

    @override
    @pytest.fixture
    def links(self) -> DocumentLinks:
        """It needs nothing."""
        return InMemoryDocumentLinks()

    @override
    @pytest.fixture
    def unavailable_links(self) -> DocumentLinks:
        """It raises what it is given."""
        return InMemoryDocumentLinks(
            failure=DocumentsUnavailableError(dependency="memory")
        )


class TestS3DocumentLinks(DocumentLinksContract):
    """The adapter on the real signer, which needs no network."""

    @override
    @pytest.fixture
    def links(self) -> DocumentLinks:
        """With the credentials every test has."""
        client = connect_to_s3(boto3.session.Session(region_name="us-east-1"))
        return S3DocumentLinks(client=client, bucket="intake")

    @override
    @pytest.fixture
    def unavailable_links(self, client_without_credentials: S3Client) -> DocumentLinks:
        """Without any."""
        return S3DocumentLinks(client=client_without_credentials, bucket="intake")
