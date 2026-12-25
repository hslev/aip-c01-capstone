"""The cursor of a list: which Claim a page ended with, as opaque text."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from typing import override
from uuid import UUID

from claims_handling.application import ClaimId, FieldProblem, InvalidInput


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


def write_cursor(claim_id: ClaimId) -> str:
    """The cursor that continues after that Claim."""
    return urlsafe_b64encode(claim_id.bytes).rstrip(b"=").decode()


def read_cursor(cursor: str) -> ClaimId:
    """The Claim that a cursor continues after.

    Raises:
        MalformedCursorError: the cursor didn't come from a previous page.
    """
    try:
        claim_id = ClaimId(UUID(bytes=urlsafe_b64decode(cursor.encode() + b"==")))
    except ValueError as error:  # binascii.Error is one too
        raise MalformedCursorError from error
    if write_cursor(claim_id) != cursor:  # the decoder skips what it can't read
        raise MalformedCursorError
    return claim_id
