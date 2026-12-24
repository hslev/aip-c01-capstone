"""Claims Handling domain: pure value objects and rules, no I/O."""

from claims_handling.domain.adjuster import Adjuster, AdjusterId
from claims_handling.domain.claim import (
    Claim,
    ClaimId,
    ClaimState,
    EnteredValue,
    FieldOrigin,
    FieldValue,
    LossDetails,
    NewClaim,
    OpenedVia,
    UploadId,
)
from claims_handling.domain.claim_number import ClaimNumber, MalformedClaimNumberError
from claims_handling.domain.errors import (
    ClaimsHandlingError,
    Conflict,
    FieldProblem,
    Forbidden,
    InvalidInput,
    NotFound,
    Unavailable,
    UpstreamError,
    UpstreamFailed,
)
from claims_handling.domain.extracted_field import (
    Box,
    ExtractedField,
    Reading,
    normalise,
    read_fields,
)
from claims_handling.domain.field_definition import (
    FIELD_DEFINITIONS,
    FORM_ORDER,
    Choice,
    FieldDefinition,
    FieldKey,
    FieldKind,
)
from claims_handling.domain.opening import Opening, OpeningKey
from claims_handling.domain.policy_number import (
    MalformedPolicyNumberError,
    PolicyNumber,
)
from claims_handling.domain.proof_of_loss import (
    Extraction,
    NotAPdfError,
    Receipt,
    TooManyPagesError,
    UnknownDocumentKeyError,
    Upload,
    is_pdf,
)
from claims_handling.domain.region import REGION_CODES, Region, UnknownRegionError

__all__ = [
    "FIELD_DEFINITIONS",
    "FORM_ORDER",
    "REGION_CODES",
    "Adjuster",
    "AdjusterId",
    "Box",
    "Choice",
    "Claim",
    "ClaimId",
    "ClaimNumber",
    "ClaimState",
    "ClaimsHandlingError",
    "Conflict",
    "EnteredValue",
    "ExtractedField",
    "Extraction",
    "FieldDefinition",
    "FieldKey",
    "FieldKind",
    "FieldOrigin",
    "FieldProblem",
    "FieldValue",
    "Forbidden",
    "InvalidInput",
    "LossDetails",
    "MalformedClaimNumberError",
    "MalformedPolicyNumberError",
    "NewClaim",
    "NotAPdfError",
    "NotFound",
    "OpenedVia",
    "Opening",
    "OpeningKey",
    "PolicyNumber",
    "Reading",
    "Receipt",
    "Region",
    "TooManyPagesError",
    "Unavailable",
    "UnknownDocumentKeyError",
    "UnknownRegionError",
    "Upload",
    "UploadId",
    "UpstreamError",
    "UpstreamFailed",
    "is_pdf",
    "normalise",
    "read_fields",
]
