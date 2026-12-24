"""Claims Handling domain: pure value objects and rules, no I/O."""

from claims_handling.domain.adjuster import Adjuster, AdjusterId
from claims_handling.domain.claim import (
    Claim,
    ClaimId,
    ClaimState,
    EnteredValue,
    FieldKey,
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
from claims_handling.domain.opening import Opening, OpeningKey
from claims_handling.domain.policy_number import (
    MalformedPolicyNumberError,
    PolicyNumber,
)
from claims_handling.domain.region import REGION_CODES, Region, UnknownRegionError

__all__ = [
    "REGION_CODES",
    "Adjuster",
    "AdjusterId",
    "Claim",
    "ClaimId",
    "ClaimNumber",
    "ClaimState",
    "ClaimsHandlingError",
    "Conflict",
    "EnteredValue",
    "FieldKey",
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
    "Region",
    "Unavailable",
    "UnknownRegionError",
    "UpstreamError",
    "UpstreamFailed",
]
