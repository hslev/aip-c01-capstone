"""My Claims: what an Adjuster sees of the Claims, and what they never see."""

import uuid

import pytest

from claims_handling.adapters import InMemoryClaims
from claims_handling.application import (
    ClaimId,
    ClaimNotFoundError,
    ClaimPageRequest,
    ClaimRequest,
    GetClaim,
    ListClaims,
    MalformedCursorError,
)

from .builders import ADJUSTER, OTHER_ADJUSTER, new_claim


async def test_an_adjuster_sees_only_their_own_claims() -> None:
    """A Claim holds a Claimant's details, so it belongs to one Adjuster only."""
    claims = InMemoryClaims()
    mine = await claims.open(new_claim(opener=ADJUSTER))
    await claims.open(new_claim(opener=OTHER_ADJUSTER))

    page = await ListClaims(claims=claims)(ClaimPageRequest(caller=ADJUSTER))

    assert page.claims == (mine,)
    assert page.next_cursor is None


async def test_pages_hold_every_claim_once_and_newest_first() -> None:
    """Even when a Claim is opened between two pages."""
    claims = InMemoryClaims()
    opened = [await claims.open(new_claim()) for _ in range(5)]
    list_claims = ListClaims(claims=claims)

    seen = []
    cursor = None
    for _ in range(3):
        page = await list_claims(
            ClaimPageRequest(caller=ADJUSTER, cursor=cursor, limit=2)
        )
        seen += page.claims
        cursor = page.next_cursor
        await claims.open(new_claim())

    assert seen == opened[::-1]
    assert cursor is None


@pytest.mark.parametrize(
    "cursor", ["", "nonsense", "a" * 21 + "!", "é", "A" * 21 + "B"]
)
async def test_a_cursor_no_page_returned_is_refused(cursor: str) -> None:
    """Silently starting over would show the first page as if it were the next."""
    with pytest.raises(MalformedCursorError) as caught:
        await ListClaims(claims=InMemoryClaims())(
            ClaimPageRequest(caller=ADJUSTER, cursor=cursor)
        )

    assert [p.field for p in caught.value.field_problems()] == ["cursor"]


async def test_another_adjusters_claim_looks_like_no_claim() -> None:
    """A different answer would tell the caller that the id exists."""
    claims = InMemoryClaims()
    theirs = await claims.open(new_claim(opener=OTHER_ADJUSTER))
    get_claim = GetClaim(claims=claims)

    for claim_id in (theirs.id, ClaimId(uuid.uuid7())):
        with pytest.raises(ClaimNotFoundError):
            await get_claim(ClaimRequest(caller=ADJUSTER, claim_id=claim_id))
    assert (
        await get_claim(ClaimRequest(caller=OTHER_ADJUSTER, claim_id=theirs.id))
        == theirs
    )
