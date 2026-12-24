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


# The dotted ones are a group on the form: the same three amounts per coverage.
type FieldKey = Literal[
    "policy_number",
    "policyholder_name",
    "property_street",
    "property_city",
    "property_state",
    "property_zip",
    "phone",
    "email",
    "date_of_loss",
    "cause_of_loss",
    "building_type",
    "occupancy",
    "coverage_a.amount_of_coverage",
    "coverage_a.deductible",
    "coverage_a.amount_claimed",
    "coverage_b.amount_of_coverage",
    "coverage_b.deductible",
    "coverage_b.amount_claimed",
    "net_amount_claimed",
    "signature_present",
    "date_signed",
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


class OpenClaimByUploadRequest(BaseModel):
    """Open a Claim from a Proof of Loss, which the caller uploads next."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    opened_by: Literal["upload"]


type OpenClaimRequest = Annotated[
    OpenClaimByFormRequest | OpenClaimByUploadRequest, Field(discriminator="opened_by")
]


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


class UploadGrant(BaseModel):
    """Permission to send one PDF of at most 10 MB straight to storage.

    POST a multipart form to `url`: every entry of `fields` as it is, then the
    file as `file`, last.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    upload_id: UUID
    url: str
    fields: dict[str, str]
    expires_at: datetime


class OpenedClaim(ClaimSummary):
    """A Claim just opened, or opened before by the same request."""

    # Null unless the Claim was opened by upload. A retry gets a new one for the
    # same upload.
    upload: UploadGrant | None


class PageBox(BaseModel):
    """A place on the document, in fractions of the page (0 to 1) from the top left."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    # The first page is 1.
    page: int
    left: float
    top: float
    width: float
    height: float


class ClaimField(BaseModel):
    """What one source says about one field."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    field: FieldKey
    origin: Literal["extraction", "form"]
    # The source's own words; null when the document doesn't have the field.
    raw: str | None
    # Canonical text: an ISO date, dollars with two decimals, a choice's code,
    # `true` or `false`. Null when the words can't be read as that.
    normalised: str | None
    # From 0 to 1, for ranking only; null for a typed value.
    confidence: float | None
    boxes: list[PageBox]


class ClaimDetail(ClaimSummary):
    """A Claim with every field known so far, in the order of the form."""

    fields: list[ClaimField]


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
    "ClaimDetail",
    "ClaimField",
    "ClaimPage",
    "ClaimState",
    "ClaimSummary",
    "FieldKey",
    "OpenClaimByFormRequest",
    "OpenClaimByUploadRequest",
    "OpenClaimRequest",
    "OpenedClaim",
    "PageBox",
    "Problem",
    "ProblemError",
    "ProblemType",
    "Region",
    "UploadGrant",
]
