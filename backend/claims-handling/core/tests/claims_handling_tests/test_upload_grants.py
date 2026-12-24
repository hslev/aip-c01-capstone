"""An upload grant: what S3 is told to accept."""

import base64
import json
import uuid
from datetime import timedelta

import pytest

from claims_handling.adapters.s3 import S3UploadGrants, connect_to_s3
from claims_handling.application import ClaimId, GrantUpload, Upload, UploadId

from .builders import NOON, FixedClock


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
            client=connect_to_s3(region="us-east-1"), bucket="intake"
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
