"""Whose Claims the sweep removes, and how old they have to be."""

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from claims_handling.adapters import InMemoryClaims
from claims_handling.application import (
    AdjusterId,
    ClaimsUnavailableError,
    DocumentsFailedError,
    SweepTestClaims,
)
from claims_handling.application.sweep_test_claims import TEST_USERNAMES

from .builders import NOON, OTHER_ADJUSTER, FixedClock, new_claim

if TYPE_CHECKING:
    from claims_handling.application import ClaimId

EVALS_ADJUSTER = AdjusterId("sub-of-evals-adjuster")
A_DAY_AGO = NOON - timedelta(days=1)
AN_INSTANT = timedelta(microseconds=1)


class _Staff:
    """Implements ``StaffUsers``."""

    def __init__(self, **sub_by_username: AdjusterId) -> None:
        self._subs = {
            name.replace("_", "-"): sub for name, sub in sub_by_username.items()
        }

    async def find(self, username: str) -> AdjusterId | None:
        return self._subs.get(username)


class _Files:
    """Implements ``ClaimFiles`` and remembers whose files it deleted."""

    def __init__(self) -> None:
        self.deleted: list[ClaimId] = []
        self.failure: Exception | None = None

    async def delete(self, claim_id: ClaimId) -> None:
        if self.failure is not None:
            raise self.failure
        self.deleted.append(claim_id)


@pytest.fixture
def claims() -> InMemoryClaims:
    """No Claims yet."""
    return InMemoryClaims()


@pytest.fixture
def files() -> _Files:
    """Storage that works."""
    return _Files()


@pytest.fixture
def sweep(claims: InMemoryClaims, files: _Files) -> SweepTestClaims:
    """The sweep at noon, in a pool with one test user and one real Adjuster."""
    return SweepTestClaims(
        staff=_Staff(evals_adjuster=EVALS_ADJUSTER, dana_reyes=OTHER_ADJUSTER),
        claims=claims,
        files=files,
        clock=FixedClock(NOON),
    )


async def test_a_test_users_claim_goes_once_it_is_older_than_24_hours(
    sweep: SweepTestClaims, claims: InMemoryClaims, files: _Files
) -> None:
    """A Claim of exactly 24 hours isn't older yet."""
    old = await claims.open(
        new_claim(opener=EVALS_ADJUSTER, opened_at=A_DAY_AGO - AN_INSTANT)
    )
    of_a_day = await claims.open(new_claim(opener=EVALS_ADJUSTER, opened_at=A_DAY_AGO))
    fresh = await claims.open(new_claim(opener=EVALS_ADJUSTER, opened_at=NOON))

    assert await sweep() == (old.id,)

    assert files.deleted == [old.id]
    left = await claims.assigned_to(EVALS_ADJUSTER, before=None, limit=9)
    assert {claim.id for claim in left} == {of_a_day.id, fresh.id}


@pytest.mark.parametrize("username", TEST_USERNAMES)
async def test_every_listed_test_user_is_swept(
    claims: InMemoryClaims, files: _Files, username: str
) -> None:
    """Also when the users listed before it don't exist in this environment."""
    test_user = AdjusterId(f"sub-of-{username}")
    lookalike = AdjusterId("sub-of-a-lookalike")
    long_ago = NOON - timedelta(days=2)
    theirs = await claims.open(new_claim(opener=test_user, opened_at=long_ago))
    kept = await claims.open(new_claim(opener=lookalike, opened_at=long_ago))
    staff = _Staff(**{username: test_user, f"{username}-2024": lookalike})
    sweep = SweepTestClaims(
        staff=staff, claims=claims, files=files, clock=FixedClock(NOON)
    )

    assert await sweep() == (theirs.id,)
    assert await claims.get(kept.id) == kept


async def test_nobody_elses_claim_is_touched_however_old(
    sweep: SweepTestClaims, claims: InMemoryClaims, files: _Files
) -> None:
    """The Claims of real Adjusters lie in the same table."""
    theirs = await claims.open(
        new_claim(opener=OTHER_ADJUSTER, opened_at=NOON - timedelta(days=999))
    )

    assert await sweep() == ()

    assert files.deleted == []
    assert await claims.get(theirs.id) == theirs


async def test_without_a_test_user_nothing_is_swept(
    claims: InMemoryClaims, files: _Files
) -> None:
    """A new environment has none; that must never mean "everybody's"."""
    kept = await claims.open(new_claim(opened_at=NOON - timedelta(days=999)))
    sweep = SweepTestClaims(
        staff=_Staff(), claims=claims, files=files, clock=FixedClock(NOON)
    )

    assert await sweep() == ()
    assert await claims.get(kept.id) == kept


async def test_a_claim_whose_files_could_not_be_deleted_is_swept_next_time(
    sweep: SweepTestClaims, claims: InMemoryClaims, files: _Files
) -> None:
    """Without its row nobody would ever find those files again."""
    old = await claims.open(
        new_claim(opener=EVALS_ADJUSTER, opened_at=NOON - timedelta(days=2))
    )
    files.failure = DocumentsFailedError(dependency="s3")
    with pytest.raises(DocumentsFailedError):
        await sweep()
    assert await claims.get(old.id) == old

    files.failure = None
    assert await sweep() == (old.id,)


async def test_an_outage_is_a_failed_sweep(files: _Files) -> None:
    """An empty answer would look like a clean environment."""
    down = InMemoryClaims(unavailable=ClaimsUnavailableError(dependency="aurora"))
    sweep = SweepTestClaims(
        staff=_Staff(evals_adjuster=EVALS_ADJUSTER),
        claims=down,
        files=files,
        clock=FixedClock(NOON),
    )

    with pytest.raises(ClaimsUnavailableError):
        await sweep()
