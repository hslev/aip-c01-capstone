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

# Nothing sends `settlement_proposed` yet. A client has to know a value before it can
# be sent, because it refuses an answer with one it doesn't know.
type ClaimState = Literal[
    "opened", "extracting", "awaiting_review", "reviewed", "settlement_proposed"
]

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


class LikelyDuplicate(BaseModel):
    """Another Claim with the same policy number and date of loss.

    It may be another Adjuster's, so this is all there is to see of it.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    claim_number: str
    # The name of the Adjuster who opened it.
    opener: str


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
    # A Review has to say that it was checked.
    likely_duplicate: LikelyDuplicate | None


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


class ReviewedField(BaseModel):
    """What the Adjuster's Review says about one field."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    field: FieldKey
    decision: Literal["accept", "correct"]
    # Canonical text, as in `ClaimField.normalised`; null when the field stays blank.
    value: str | None


class ClaimWarning(BaseModel):
    """Fields that don't fit together. A hint for the Adjuster; it blocks nothing."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    # Nothing sends the last three yet; see `ClaimState`.
    check: Literal[
        "net_amount_mismatch",
        "claimed_above_coverage",
        "signed_before_loss",
        "signed_late",
        "unsigned",
        "undated",
    ]
    fields: list[FieldKey]


class DocumentLink(BaseModel):
    """Where to read the uploaded PDF, for a few minutes and without a token."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    url: str
    expires_at: datetime


class ClaimDetail(ClaimSummary):
    """A Claim with every field known so far, in the order of the form."""

    fields: list[ClaimField]
    # Every field once the Claim is Reviewed, empty before.
    reviewed: list[ReviewedField]
    # A Review can't be submitted while one of these has no value.
    required_fields: list[FieldKey]
    warnings: list[ClaimWarning]
    # Why the document gave no fields; null when it did, or isn't read yet.
    extraction_failure: (
        Literal["not_a_pdf", "too_many_pages", "not_a_proof_of_loss", "failed"] | None
    )
    # The fields were read, but there is no copy of the document without its personal
    # details. The Review doesn't need one.
    redaction_failed: bool
    # Null until a document has arrived.
    document: DocumentLink | None
    # The upload that counts now, whether its document has arrived or not; null for a
    # Claim opened by form that never asked for one.
    upload_id: UUID | None


class AcceptFieldRequest(BaseModel):
    """The field is right as it was read, or as it was typed when nothing was read."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: Literal["accept"]


class CorrectFieldRequest(BaseModel):
    """The field is something else."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: Literal["correct"]
    # As a person would write it, or canonical. Empty means the document has none.
    value: Annotated[str, Field(max_length=500)]


type FieldDecision = Annotated[
    AcceptFieldRequest | CorrectFieldRequest, Field(discriminator="decision")
]


class SubmitReviewRequest(BaseModel):
    """The Adjuster's decision on every field.

    A field left out is answered as `undecided`, like every other field that keeps the
    Review from being submitted: `/fields/<field>` with `undecided`, `required` or
    `unparsable`. A Likely Duplicate nobody checked is answered as
    `/duplicate_acknowledged` with `required`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    fields: dict[FieldKey, FieldDecision]
    # The `upload_id` of the detail the decisions were made on. A 409 says that another
    # document came since; without it, the decisions count for whatever is there now.
    upload_id: UUID | None = None
    duplicate_acknowledged: bool = False


class ClaimPage(BaseModel):
    """One page of the caller's Claims, newest first."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    claims: list[ClaimSummary]
    # Pass it as `cursor` for the next page; null on the last one.
    next_cursor: str | None


type ItemLocation = Literal[
    "basement", "below_elevated_floor", "living_area", "detached_garage", "outside"
]
# The codes of the reviewed fields with the same names.
type BuildingType = Literal[
    "single_family",
    "two_to_four_family",
    "multi_family",
    "condominium",
    "non_residential",
]
type Occupancy = Literal[
    "principal_residence",
    "seasonal_residence",
    "owner_commercial",
    "owner_municipal",
    "owner_unoccupied",
    "tenant_occupied",
]

# Not blank. The domain also refuses the one character that the database can't store.
type SheetText = Annotated[str, Field(max_length=300, pattern=r"\S")]
# Up to $10 million. Strict, so that a fraction of a cent isn't rounded in silence.
type ReplacementCost = Annotated[int, Field(strict=True, ge=1, le=1_000_000_000)]
type StatedAmount = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]


class DamagedItemRequest(BaseModel):
    """One thing the flood damaged, or one piece of repair work."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Made by the client, and the same in every later save.
    id: UUID
    # With how many or how much there was.
    description: SheetText
    location: ItemLocation
    # New, today, for everything the description names.
    replacement_cost_cents: ReplacementCost
    # Null when nobody knows.
    age_years: Annotated[int, Field(strict=True, ge=0, le=150)] | None
    # What it was like before the flood; null rather than blank.
    condition_note: SheetText | None


class SettlementFactsRequest(BaseModel):
    """What the Adjuster adds to the Review about the building and its coverage.

    Null means that nobody has said, never "no coverage" or $0. A fact that the Review
    has a value for is refused with `already_reviewed`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    full_replacement_cost_cents: ReplacementCost | None
    # Whether it is an elevated building where the Policy limits what it covers below
    # the lowest elevated floor.
    below_floor_limits: Literal["yes", "no", "unknown"]
    coverage_a_limit_cents: StatedAmount | None
    coverage_a_deductible_cents: StatedAmount | None
    coverage_b_limit_cents: StatedAmount | None
    coverage_b_deductible_cents: StatedAmount | None
    building_type: BuildingType | None
    occupancy: Occupancy | None


class ReplaceSettlementSheetRequest(BaseModel):
    """The whole sheet as it should be from now on: whatever is left out is gone."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # The `revision` that was changed. A 409 says that another change came since.
    # Sending what is stored already always succeeds.
    revision: Annotated[int, Field(strict=True, ge=0)]
    items: Annotated[list[DamagedItemRequest], Field(max_length=30)]
    facts: SettlementFactsRequest


class DamagedItem(BaseModel):
    """One thing the flood damaged, as it is stored."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: UUID
    description: str
    location: ItemLocation
    replacement_cost_cents: int
    age_years: int | None
    condition_note: str | None


class SettlementFacts(BaseModel):
    """What the Adjuster added to the Review; null where nobody has said."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    full_replacement_cost_cents: int | None
    below_floor_limits: Literal["yes", "no", "unknown"]
    coverage_a_limit_cents: int | None
    coverage_a_deductible_cents: int | None
    coverage_b_limit_cents: int | None
    coverage_b_deductible_cents: int | None
    building_type: BuildingType | None
    occupancy: Occupancy | None


class SettlementSheet(BaseModel):
    """What a settlement is based on, beside the Review."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    # 0 until the first change.
    revision: int
    items: list[DamagedItem]
    facts: SettlementFacts


class SettlementWarning(BaseModel):
    """Something about the building or coverage to check. It blocks nothing."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    # Nothing sends one yet; see `ClaimState`.
    check: Literal[
        "loss_avoidance_only",
        "condominium_as_one_unit",
        "underinsured",
        "building_not_insured",
        "payable_above_claimed",
    ]


class Settlement(BaseModel):
    """Everything about settling one Claim."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    sheet: SettlementSheet
    warnings: list[SettlementWarning]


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
    "AcceptFieldRequest",
    "BuildingType",
    "ClaimDetail",
    "ClaimField",
    "ClaimPage",
    "ClaimState",
    "ClaimSummary",
    "ClaimWarning",
    "CorrectFieldRequest",
    "DamagedItem",
    "DamagedItemRequest",
    "DocumentLink",
    "FieldDecision",
    "FieldKey",
    "ItemLocation",
    "LikelyDuplicate",
    "Occupancy",
    "OpenClaimByFormRequest",
    "OpenClaimByUploadRequest",
    "OpenClaimRequest",
    "OpenedClaim",
    "PageBox",
    "Problem",
    "ProblemError",
    "ProblemType",
    "Region",
    "ReplaceSettlementSheetRequest",
    "ReviewedField",
    "Settlement",
    "SettlementFacts",
    "SettlementFactsRequest",
    "SettlementSheet",
    "SettlementWarning",
    "SubmitReviewRequest",
    "UploadGrant",
]
