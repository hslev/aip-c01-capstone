"""Removing the Claims that ``cloud`` tests leave behind."""

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claims_handling.application.ports import (
        ClaimFiles,
        Claims,
        Clock,
        StaffUsers,
    )
    from claims_handling.domain import ClaimId

# Every user whose Claims are test data, by exact Cognito username. Add one here when
# a task creates another test user. Never a setting or a rule such as an email domain:
# a wrong value or guess would delete a real Adjuster's Claims.
TEST_USERNAMES = (
    # `mise run //infra:users:evals-adjuster`
    "evals-adjuster",
    # `mise run //infra:users:cloud-test-users`. The API refuses the Analyst, but the
    # test of that would open a Claim if it ever stopped.
    "test-second-adjuster",
    "test-analyst",
)
_KEPT_FOR = timedelta(hours=24)


@dataclass(frozen=True, slots=True, kw_only=True)
class SweepTestClaims:
    """Delete test users' Claims older than 24 hours, with their files."""

    staff: StaffUsers
    claims: Claims
    files: ClaimFiles
    clock: Clock

    async def __call__(self) -> tuple[ClaimId, ...]:
        """Return the Claims it removed.

        It stops at the first failure and can run again at any time: a Claim keeps
        its row until its files are gone, so the next run finds it.
        """
        opened_before = self.clock.now() - _KEPT_FOR
        swept: list[ClaimId] = []
        for username in TEST_USERNAMES:
            adjuster = await self.staff.find(username)
            if adjuster is None:
                continue
            for claim_id in await self.claims.opened_before(
                opened_before, adjuster=adjuster
            ):
                await self.files.delete(claim_id)
                if await self.claims.remove(
                    claim_id, adjuster=adjuster, opened_before=opened_before
                ):
                    swept.append(claim_id)
        return tuple(swept)
