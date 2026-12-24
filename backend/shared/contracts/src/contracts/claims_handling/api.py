"""The Claims Handling REST API: every body it accepts and returns (#100).

The API's resolver uses these models as they are, and the OpenAPI document that
the gateway, the web client and the compatibility check read is generated from it.

Requests forbid unknown keys, so a typo fails instead of being dropped. Responses
ignore them, so an older client accepts a newer API's extra field.
"""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# Spelled out, so the OpenAPI document and the generated client list every one.
type Region = Literal[
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL",
    "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT",
    "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
    "DC", "AS", "GU", "MP", "PR", "VI",
]  # fmt: skip

type ClaimState = Literal["opened", "extracting", "awaiting_review", "reviewed"]

# The error categories of ADR 0003. A failure with no meaning to the caller is
# RFC 9457's own `about:blank`.
type ProblemType = Literal[
    "InvalidInput",
    "NotFound",
    "Conflict",
    "Forbidden",
    "Unavailable",
    "UpstreamFailed",
    "about:blank",
]


class OpenClaimByFormRequest(BaseModel):
    """Open a Claim from typed details."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    opened_by: Literal["form"]
    # Two letters and eight digits. Case, spaces and hyphens don't count.
    policy_number: Annotated[
        str,
        Field(
            max_length=40,
            pattern=r"^\s*[A-Za-z][\s\-]*[A-Za-z]([\s\-]*[0-9]){8}\s*$",
        ),
    ]
    date_of_loss: date
    region: Region


class ClaimSummary(BaseModel):
    """A Claim as the worklist shows it."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    claim_id: UUID
    claim_number: str
    state: ClaimState
    opened_by: Literal["form", "upload"]
    opened_at: datetime
    # Null until a document that names the policyholder was read.
    policyholder_name: str | None


class ClaimPage(BaseModel):
    """One page of the caller's Claims, newest first."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    claims: list[ClaimSummary]
    # Pass it as `cursor` for the next page; null on the last one.
    next_cursor: str | None


class ProblemError(BaseModel):
    """One value to change: a JSON pointer into the request, and a stable code."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    path: str
    code: str


class Problem(BaseModel):
    """Every error, as RFC 9457 problem details (`application/problem+json`)."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    type: ProblemType
    title: str
    status: int
    detail: str
    # Empty unless `status` is 422.
    errors: list[ProblemError] = []


__all__ = [
    "ClaimPage",
    "ClaimState",
    "ClaimSummary",
    "OpenClaimByFormRequest",
    "Problem",
    "ProblemError",
    "ProblemType",
    "Region",
]
