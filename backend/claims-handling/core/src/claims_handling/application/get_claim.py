"""Reading one Claim, alone or with what is known of its fields."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from claims_handling.application.ports import ClaimNotFoundError
from claims_handling.domain import (
    ClaimState,
    ExtractionFailure,
    Upload,
    cross_check,
)

if TYPE_CHECKING:
    from claims_handling.application.ports import (
        Claims,
        Clock,
        DocumentLink,
        DocumentLinks,
    )
    from claims_handling.domain import (
        AdjusterId,
        Claim,
        ClaimId,
        CrossCheckWarning,
        FieldValue,
        LikelyDuplicate,
        ReviewedField,
    )

_READ = frozenset({ClaimState.AWAITING_REVIEW, ClaimState.REVIEWED})


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimRequest:
    """Command: which Claim, and who asks."""

    caller: AdjusterId
    claim_id: ClaimId


@dataclass(frozen=True, slots=True, kw_only=True)
class GetClaim:
    """Read a Claim as its assigned Adjuster."""

    claims: Claims

    async def __call__(self, cmd: ClaimRequest) -> Claim:
        """Return the Claim if it is the caller's.

        Raises:
            ClaimNotFoundError: there is none, or it is another Adjuster's.
                The same error for both, so that ids can't be probed.
        """
        claim = await self.claims.get(cmd.claim_id)
        if claim.assignee != cmd.caller:
            raise ClaimNotFoundError(claim_id=cmd.claim_id)
        return claim


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimDetail:
    """A Claim with everything its Review needs."""

    claim: Claim
    fields: tuple[FieldValue, ...]
    # Empty until the Claim is Reviewed.
    reviewed: tuple[ReviewedField, ...]
    warnings: tuple[CrossCheckWarning, ...]
    # Why there are no extracted fields; None if there are, or may still be.
    failure: ExtractionFailure | None
    # None until a document has been read, or given up on.
    document: DocumentLink | None
    # Another Claim about the same loss, to be checked before the Review ends.
    likely_duplicate: LikelyDuplicate | None


@dataclass(frozen=True, slots=True, kw_only=True)
class GetClaimDetail:
    """Read a Claim and its fields as its assigned Adjuster."""

    claims: Claims
    links: DocumentLinks
    clock: Clock

    async def __call__(self, cmd: ClaimRequest) -> ClaimDetail:
        """Return the Claim with its fields if it is the caller's.

        Raises:
            ClaimNotFoundError: there is none, or it is another Adjuster's.
        """
        claim = await GetClaim(claims=self.claims)(cmd)
        fields = await self.claims.field_values(claim.id)
        is_reviewed = claim.state is ClaimState.REVIEWED
        return ClaimDetail(
            claim=claim,
            fields=fields,
            reviewed=await self.claims.reviewed_fields(claim.id) if is_reviewed else (),
            # They guide a Review; one that is over took them into account.
            warnings=() if is_reviewed else cross_check(fields),
            failure=None
            if claim.extraction_error is None
            else ExtractionFailure.of(claim.extraction_error),
            document=await self._document_of(claim),
            likely_duplicate=await self.claims.likely_duplicate(claim.id),
        )

    async def _document_of(self, claim: Claim) -> DocumentLink | None:
        if claim.current_upload_id is None or claim.state not in _READ:
            return None
        return await self.links.link(
            Upload(claim_id=claim.id, id=claim.current_upload_id), now=self.clock.now()
        )
