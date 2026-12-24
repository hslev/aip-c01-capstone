"""Claims Handling domain: pure value objects and rules, no I/O."""

from claims_handling.domain.adjuster import Adjuster, AdjusterId
from claims_handling.domain.claim import (
    Claim,
    ClaimId,
    ClaimState,
    EnteredValue,
    LossDetails,
    NewClaim,
    OpenedVia,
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
from claims_handling.domain.region import REGION_CODES, Region, UnknownRegionError

__all__ = [
    "FIELD_DEFINITIONS",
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
    "FieldDefinition",
    "FieldKey",
    "FieldKind",
    "FieldProblem",
    "Forbidden",
    "InvalidInput",
    "LossDetails",
    "MalformedClaimNumberError",
    "MalformedPolicyNumberError",
    "NewClaim",
    "NotFound",
    "OpenedVia",
    "Opening",
    "OpeningKey",
    "PolicyNumber",
    "Reading",
    "Region",
    "Unavailable",
    "UnknownRegionError",
    "UpstreamError",
    "UpstreamFailed",
    "normalise",
    "read_fields",
]
