"""Removing the Claims that ``cloud`` tests and Personas leave behind."""

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, override

from claims_handling.domain import InvalidInput

if TYPE_CHECKING:
    from datetime import datetime

    from claims_handling.application.ports import (
        ClaimFiles,
        Claims,
        Clock,
        PipelineRuns,
        StaffUsers,
    )
    from claims_handling.domain import AdjusterId, ClaimId

# Every user whose Claims are test data, by exact Cognito username. Add one here when
# a task creates another test user. Never a setting or a rule such as an email domain:
# a wrong value or guess would delete a real Adjuster's Claims.
TEST_USERNAMES = (
    # `mise run //infra:users:evals-adjuster`
    "evals-adjuster",
    # `mise run //infra:users:cloud-test-users`. The API refuses the Analyst and
    # the developer, but a test of that would open a Claim if it ever stopped.
    "test-second-adjuster",
    "test-analyst",
    "test-developer",
    # `mise run //infra:users:personas`. Written out like the rest, never read from the
    # Persona file; `mise run check-swept-personas` fails if one is missing. Those with
    # no right to open a Claim are here in case a bug ever lets them.
    "persona-adjuster-fl",
    "persona-adjuster-tx",
    "persona-supervisor-fl",
    "persona-analyst",
    "persona-admin",
)
_KEPT_FOR = timedelta(hours=24)


@dataclass(kw_only=True)
class NotATestUserError(InvalidInput):
    """Somebody asked to sweep the Claims of a user who isn't in ``TEST_USERNAMES``."""

    @override
    def __str__(self) -> str:
        return "not a test user"


@dataclass(frozen=True, slots=True, kw_only=True)
class SweepRequest:
    """Whose Claims to remove.

    Without ``owner``, every test user's Claims older than 24 hours; with it, only
    that test user's, but whatever their age.
    """

    owner: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SweptTestClaims:
    """The Claims that are gone now."""

    claim_ids: tuple[ClaimId, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SweepTestClaims:
    """Delete test users' Claims, with their files and unfinished runs."""

    staff: StaffUsers
    claims: Claims
    files: ClaimFiles
    runs: PipelineRuns
    clock: Clock

    async def __call__(self, cmd: SweepRequest) -> SweptTestClaims:
        """Remove the Claims and say which they were.

        It stops at the first failure and can run again at any time: a Claim keeps
        its row until its runs are stopped and its files are gone, so the next sweep
        finds it.

        Raises:
            NotATestUserError: ``owner`` isn't one.
        """
        owner = cmd.owner
        if owner is None:
            usernames, opened_before = TEST_USERNAMES, self.clock.now() - _KEPT_FOR
        elif owner in TEST_USERNAMES:
            usernames, opened_before = (owner,), self.clock.now()
        else:
            raise NotATestUserError
        swept: list[ClaimId] = []
        for username in usernames:
            adjuster = await self.staff.find(username)
            if adjuster is not None:
                swept += await self._sweep(adjuster, opened_before=opened_before)
        return SweptTestClaims(claim_ids=tuple(swept))

    async def _sweep(
        self, adjuster: AdjusterId, *, opened_before: datetime
    ) -> list[ClaimId]:
        swept: list[ClaimId] = []
        for claim_id in await self.claims.opened_before(
            opened_before, adjuster=adjuster
        ):
            for run in await self.claims.unfinished_runs(claim_id):
                await self.runs.stop(run)
            await self.files.delete(claim_id)
            if await self.claims.remove(
                claim_id, adjuster=adjuster, opened_before=opened_before
            ):
                swept.append(claim_id)
        return swept
