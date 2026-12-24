"""Listing an Adjuster's own Claims, a page at a time."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claims_handling.application.ports import Claims
    from claims_handling.domain import AdjusterId, Claim, ClaimId


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimPageRequest:
    """Command: whose Claims, and which page of them."""

    caller: AdjusterId
    # The last Claim of the page before it; None asks for the first page.
    before: ClaimId | None = None
    limit: int = 50


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimPage:
    """Some Claims, newest first, and what the next page starts after, if any."""

    claims: tuple[Claim, ...]
    next_before: ClaimId | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ListClaims:
    """List the Claims assigned to the caller, and only those."""

    claims: Claims

    async def __call__(self, cmd: ClaimPageRequest) -> ClaimPage:
        """Return one page.

        It starts after a Claim, not at a position, so one opened meanwhile neither
        repeats nor hides another.
        """
        # One more than asked for tells whether another page follows.
        found = await self.claims.assigned_to(
            cmd.caller, before=cmd.before, limit=cmd.limit + 1
        )
        page = found[: cmd.limit]
        next_before = page[-1].id if len(found) > cmd.limit else None
        return ClaimPage(claims=page, next_before=next_before)
