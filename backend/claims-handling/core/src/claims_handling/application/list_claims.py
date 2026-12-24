"""Listing an Adjuster's own Claims, a page at a time."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from typing import TYPE_CHECKING, override
from uuid import UUID

from claims_handling.domain import ClaimId, FieldProblem, InvalidInput

if TYPE_CHECKING:
    from claims_handling.application.ports import Claims
    from claims_handling.domain import AdjusterId, Claim


@dataclass(kw_only=True)
class MalformedCursorError(InvalidInput):
    """The cursor isn't one that a previous page returned."""

    @override
    def field_problems(self) -> tuple[FieldProblem, ...]:
        """Point at the cursor."""
        return (FieldProblem(field="cursor", code="malformed_cursor"),)

    @override
    def __str__(self) -> str:
        return "not a cursor this list returned"


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimPageRequest:
    """Command: whose Claims, and which page of them."""

    caller: AdjusterId
    cursor: str | None = None
    limit: int = 50


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimPage:
    """Some Claims, newest first, and the cursor of the next page if there is one."""

    claims: tuple[Claim, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ListClaims:
    """List the Claims assigned to the caller, and only those."""

    claims: Claims

    async def __call__(self, cmd: ClaimPageRequest) -> ClaimPage:
        """Return one page.

        A cursor marks the last Claim seen, not a position, so a Claim opened
        meanwhile neither repeats nor hides one.

        Raises:
            MalformedCursorError: the cursor didn't come from a previous page.
        """
        before = None if cmd.cursor is None else _claim_id_of(cmd.cursor)
        # One more than asked for tells whether another page follows.
        found = await self.claims.assigned_to(
            cmd.caller, before=before, limit=cmd.limit + 1
        )
        page = found[: cmd.limit]
        next_cursor = _cursor_of(page[-1].id) if len(found) > cmd.limit else None
        return ClaimPage(claims=page, next_cursor=next_cursor)


def _cursor_of(claim_id: ClaimId) -> str:
    return urlsafe_b64encode(claim_id.bytes).rstrip(b"=").decode()


def _claim_id_of(cursor: str) -> ClaimId:
    try:
        claim_id = ClaimId(UUID(bytes=urlsafe_b64decode(cursor.encode() + b"==")))
    except ValueError as error:  # binascii.Error is one too
        raise MalformedCursorError from error
    if _cursor_of(claim_id) != cursor:  # the decoder skips characters it can't read
        raise MalformedCursorError
    return claim_id
