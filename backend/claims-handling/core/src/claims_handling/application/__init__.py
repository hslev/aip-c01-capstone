"""Claims Handling use cases, their ports and the error categories they raise."""

from claims_handling.application.get_claim import (
    ClaimDetail,
    ClaimRequest,
    GetClaim,
    GetClaimDetail,
)
from claims_handling.application.grant_upload import GrantUpload
from claims_handling.application.list_claims import (
    ClaimPage,
    ClaimPageRequest,
    ListClaims,
    MalformedCursorError,
)
from claims_handling.application.open_claim import (
    OpenClaim,
    OpenClaimByForm,
    OpenClaimByUpload,
)
from claims_handling.application.ports import (
    ClaimAlreadyOpenedError,
    ClaimNotFoundError,
    Claims,
    ClaimsStoreFailedError,
    ClaimsUnavailableError,
    Clock,
    IdGenerator,
    UploadGrant,
    UploadGrants,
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
    FieldValue,
    Forbidden,
    InvalidInput,
    NotFound,
    Unavailable,
    Upload,
    UploadId,
    UpstreamFailed,
)

__all__ = [
    "AdjusterId",
    "Claim",
    "ClaimAlreadyOpenedError",
    "ClaimDetail",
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
    "FieldValue",
    "Forbidden",
    "GetClaim",
    "GetClaimDetail",
    "GrantUpload",
    "IdGenerator",
    "InvalidInput",
    "ListClaims",
    "MalformedCursorError",
    "NotFound",
    "OpenClaim",
    "OpenClaimByForm",
    "OpenClaimByUpload",
    "Unavailable",
    "Upload",
    "UploadGrant",
    "UploadGrants",
    "UploadId",
    "UpstreamFailed",
]
