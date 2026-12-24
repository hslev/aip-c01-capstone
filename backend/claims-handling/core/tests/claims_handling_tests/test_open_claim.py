"""Opening a Claim by form."""

from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, override

import pytest

from claims_handling.adapters import InMemoryClaims
from claims_handling.application import FieldProblem, InvalidInput, OpenClaim
from claims_handling.domain import ClaimState, OpenedVia

from .builders import ADJUSTER, OTHER_ADJUSTER, FixedClock, SequentialIds, open_by_form

if TYPE_CHECKING:
    from claims_handling.application import Claim
    from claims_handling.domain import NewClaim


class _RecordingClaims(InMemoryClaims):
    """Keeps what it was asked to store, which no read returns yet."""

    def __init__(self) -> None:
        super().__init__()
        self.opened: list[NewClaim] = []

    @override
    async def open(self, new_claim: NewClaim) -> Claim:
        self.opened.append(new_claim)
        return await super().open(new_claim)


def _open_claim(clock: FixedClock | None = None) -> OpenClaim:
    return OpenClaim(
        claims=InMemoryClaims(), clock=clock or FixedClock(), ids=SequentialIds()
    )


async def test_claim_opened_by_form_is_assigned_to_its_opener() -> None:
    """The opener works the Claim, so nobody has to assign it first."""
    claim = await _open_claim()(open_by_form(caller=ADJUSTER))

    assert claim.assignee == ADJUSTER
    assert claim.state is ClaimState.OPENED
    assert claim.opened_via is OpenedVia.FORM
    assert claim.policyholder_name is None


async def test_a_key_belongs_to_the_adjuster_who_sent_it() -> None:
    """Another Adjuster's same key must never lead to the first one's Claim."""
    open_claim = _open_claim()

    mine, again, theirs = [
        await open_claim(open_by_form(caller=caller, idempotency_key="same-key"))
        for caller in (ADJUSTER, ADJUSTER, OTHER_ADJUSTER)
    ]

    assert mine == again
    assert (theirs.id != mine.id, theirs.assignee) == (True, OTHER_ADJUSTER)


async def test_the_key_itself_is_never_stored() -> None:
    """It comes from outside, so it may hold anything; a hash of it can't."""
    claims = _RecordingClaims()

    await OpenClaim(claims=claims, clock=FixedClock(), ids=SequentialIds())(
        open_by_form(idempotency_key="planted")
    )

    assert "planted" not in repr(claims.opened)


async def test_claim_numbers_count_up_and_start_over_each_utc_year() -> None:
    """Staff read a Claim Number as the n-th Claim of its year."""
    clock = FixedClock(datetime(2026, 12, 31, 23, 59, tzinfo=UTC))
    open_claim = _open_claim(clock)

    numbers = [str((await open_claim(open_by_form())).number) for _ in range(2)]
    clock.moment = datetime(2027, 1, 1, tzinfo=UTC)
    numbers.append(str((await open_claim(open_by_form())).number))

    assert numbers == ["CLM-2026-000001", "CLM-2026-000002", "CLM-2027-000001"]


@pytest.mark.parametrize(
    ("policy_number", "region", "problem"),
    [
        ("12345678", "FL", ("policy_number", "malformed_policy_number")),
        ("FL1234567٣", "FL", ("policy_number", "malformed_policy_number")),
        ("FL12345678", "XX", ("region", "unknown_region")),
    ],
)
async def test_a_detail_that_cannot_be_right_opens_no_claim(
    policy_number: str, region: str, problem: tuple[str, str]
) -> None:
    """The form marks the field, and the message never repeats what was typed."""
    open_claim = _open_claim()

    with pytest.raises(InvalidInput) as caught:
        await open_claim(open_by_form(policy_number=policy_number, region=region))

    assert caught.value.field_problems() == (
        FieldProblem(field=problem[0], code=problem[1]),
    )
    assert policy_number not in str(caught.value)
    assert str((await open_claim(open_by_form())).number) == "CLM-2026-000001"


async def test_entered_details_are_kept_as_typed_and_in_canonical_form() -> None:
    """Review shows what the Adjuster typed; a Likely Duplicate compares the rest."""
    stored = open_by_form(policy_number=" fl-1234 5678", region="pr ")
    claims = _RecordingClaims()

    await OpenClaim(claims=claims, clock=FixedClock(), ids=SequentialIds())(stored)

    (new_claim,) = claims.opened
    assert str(new_claim.policy_number) == "FL12345678"
    assert new_claim.date_of_loss == date(2026, 4, 30)
    assert {e.key.value: (e.raw, e.normalised) for e in new_claim.entered} == {
        "policy_number": (" fl-1234 5678", "FL12345678"),
        "date_of_loss": ("2026-04-30", "2026-04-30"),
        "property_state": ("PR", "PR"),
    }
