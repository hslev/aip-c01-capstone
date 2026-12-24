"""Claims Handling use cases, their ports and the error categories they raise."""

from claims_handling.application.get_claim import ClaimRequest, GetClaim
from claims_handling.application.list_claims import (
    ClaimPage,
    ClaimPageRequest,
    ListClaims,
    MalformedCursorError,
)
from claims_handling.application.open_claim import OpenClaim, OpenClaimByForm
from claims_handling.application.ports import (
    ClaimAlreadyOpenedError,
    ClaimNotFoundError,
    Claims,
    ClaimsStoreFailedError,
    ClaimsUnavailableError,
    Clock,
    IdGenerator,
)

# Re-exported: an entrypoint names these to call a use case or map its errors,
# and it never imports the domain.
from claims_handling.domain import (
    AdjusterId,
    Claim,
    ClaimId,
    ClaimsHandlingError,
    Conflict,
    FieldProblem,
    Forbidden,
    InvalidInput,
    NotFound,
    Unavailable,
    UpstreamFailed,
)

__all__ = [
    "AdjusterId",
    "Claim",
    "ClaimAlreadyOpenedError",
    "ClaimId",
    "ClaimNotFoundError",
    "ClaimPage",
    "ClaimPageRequest",
    "ClaimRequest",
    "Claims",
    "ClaimsHandlingError",
    "ClaimsStoreFailedError",
    "ClaimsUnavailableError",
    "Clock",
    "Conflict",
    "FieldProblem",
    "Forbidden",
    "GetClaim",
    "IdGenerator",
    "InvalidInput",
    "ListClaims",
    "MalformedCursorError",
    "NotFound",
    "OpenClaim",
    "OpenClaimByForm",
    "Unavailable",
    "UpstreamFailed",
]
