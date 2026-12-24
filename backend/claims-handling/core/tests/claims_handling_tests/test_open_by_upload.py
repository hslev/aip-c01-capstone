"""Opening a Claim by uploading its Proof of Loss."""

import uuid

import pytest

from claims_handling.adapters import InMemoryClaims, InMemoryDocumentLinks
from claims_handling.application import (
    ClaimNotFoundError,
    ClaimRequest,
    GetClaimDetail,
    OpenClaim,
)
from claims_handling.domain import (
    ClaimId,
    ClaimState,
    InvalidInput,
    OpenedVia,
    Upload,
    UploadId,
)

from .builders import (
    ADJUSTER,
    OTHER_ADJUSTER,
    FixedClock,
    SequentialIds,
    extraction,
    open_by_form,
    open_by_upload,
    receipt,
    token,
    upload_of,
)


def _open_claim(claims: InMemoryClaims) -> OpenClaim:
    return OpenClaim(claims=claims, clock=FixedClock(), ids=SequentialIds())


async def test_a_claim_opened_by_upload_is_opened_before_the_document_comes() -> None:
    """The Adjuster has a Claim Number even when the upload fails."""
    claim = await _open_claim(InMemoryClaims())(open_by_upload())

    assert (claim.state, claim.opened_via) == (ClaimState.OPENED, OpenedVia.UPLOAD)
    assert str(claim.number) == "CLM-2026-000001"
    assert claim.current_upload_id not in {None, claim.id}


async def test_a_repeated_open_waits_for_the_same_upload() -> None:
    """The first grant may be in use already, so its key must stay the right one."""
    open_claim = _open_claim(InMemoryClaims())

    first = await open_claim(open_by_upload(idempotency_key="k"))
    again = await open_claim(open_by_upload(idempotency_key="k"))
    by_form = await open_claim(open_by_form())

    assert again == first
    assert by_form.current_upload_id is None


async def test_the_detail_shows_the_fields_to_the_assigned_adjuster_only() -> None:
    """They hold a Claimant's name and address."""
    claims = InMemoryClaims()
    claim = await _open_claim(claims)(open_by_upload())
    await claims.receive(receipt(upload_of(claim)))
    await claims.record(
        extraction(upload_of(claim), phone="(239) 555-0142"), task_token=token("t")
    )
    get_detail = GetClaimDetail(
        claims=claims, links=InMemoryDocumentLinks(), clock=FixedClock()
    )

    detail = await get_detail(ClaimRequest(caller=ADJUSTER, claim_id=claim.id))

    assert detail.claim.state is ClaimState.AWAITING_REVIEW
    assert {v.key.value: v.normalised for v in detail.fields}["phone"] == "2395550142"
    with pytest.raises(ClaimNotFoundError):
        await get_detail(ClaimRequest(caller=OTHER_ADJUSTER, claim_id=claim.id))


def test_an_object_key_names_its_upload_both_ways() -> None:
    """The event carries only the key, and it decides which Claim changes."""
    upload = Upload(claim_id=ClaimId(uuid.uuid7()), id=UploadId(uuid.uuid7()))

    assert Upload.from_key(upload.key) == upload


@pytest.mark.parametrize(
    "key",
    [
        "claims/1/proof-of-loss/2.pdf",
        f"claims/{uuid.UUID(int=1)}/proof-of-loss/{uuid.UUID(int=2)}.pdf.exe",
        f"extraction/{uuid.UUID(int=1)}/{uuid.UUID(int=2)}/result.json",
    ],
)
def test_a_key_no_grant_names_is_no_upload(key: str) -> None:
    """Something else wrote it, so no Claim may change for it."""
    with pytest.raises(InvalidInput, match="isn't an uploaded"):
        Upload.from_key(key)
