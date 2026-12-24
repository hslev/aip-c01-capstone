"""The routes: HTTP in, one use case, HTTP out. The OpenAPI document is their mirror."""

import logging
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Annotated, Any
from uuid import UUID  # noqa: TC003 -- the resolver reads it at runtime (expires 2027-12-31)

from aws_lambda_powertools.event_handler import APIGatewayRestResolver, Response
from aws_lambda_powertools.event_handler.openapi.params import Body, Header, Path, Query

from capstone_platform.tracing import annotate
from claims_handling.application import (
    REQUIRED_FIELDS,
    AdjusterId,
    ClaimId,
    ClaimPageRequest,
    ClaimRequest,
    FieldDecision,
    FieldKey,
    OpenClaimByForm,
    OpenClaimByUpload,
    ReviewSubmission,
    Upload,
)
from claims_handling_api.problems import PROBLEM_JSON, category_of, problem_for
from contracts.claims_handling.api import (
    ClaimDetail,
    ClaimField,
    ClaimPage,
    ClaimSummary,
    ClaimWarning,
    CorrectFieldRequest,
    DocumentLink,
    OpenClaimByFormRequest,
    OpenClaimByUploadRequest,
    OpenClaimRequest,
    OpenedClaim,
    PageBox,
    Problem,
    ReviewedField,
    SubmitReviewRequest,
    UploadGrant,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aws_lambda_powertools.event_handler.openapi.types import OpenAPIResponse

    from capstone_platform import HandlerRunner
    from claims_handling.application import (
        Claim,
        FieldValue,
        GetClaim,
        GetClaimDetail,
        GrantUpload,
        ListClaims,
        OpenClaim,
        SubmitReview,
        SubmittedReview,
    )
    from claims_handling.application import ClaimDetail as KnownClaim
    from claims_handling_api.open_once import OpenOnce

_PAGE_SIZE = 50
_LARGEST_PAGE = 100
# The failures every route can answer with.
_ANY_ROUTE = (403, 500, 502, 503)

_log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class UseCases:
    """Everything the routes can run."""

    open_claim: OpenClaim
    grant_upload: GrantUpload
    get_claim: GetClaim
    get_claim_detail: GetClaimDetail
    list_claims: ListClaims
    submit_review: SubmitReview


@dataclass(frozen=True, slots=True, kw_only=True)
class Caller:
    """The Adjuster the ID token names."""

    id: AdjusterId
    display_name: str

    @classmethod
    def from_claims(cls, claims: Mapping[str, Any]) -> Caller:
        """Read the token's claims, which the gateway has already verified."""
        return cls(
            id=AdjusterId(claims["sub"]),
            display_name=claims.get("name") or claims["email"],
        )


def create_app(
    *, use_cases: UseCases, open_once: OpenOnce, runner: HandlerRunner
) -> APIGatewayRestResolver:
    """Build the resolver around the use cases."""
    app = APIGatewayRestResolver(
        enable_validation=True,
        # Without it our own invalid response would be answered as the caller's 422.
        response_validation_error_http_code=HTTPStatus.INTERNAL_SERVER_ERROR,
    )
    app.exception_handler(Exception)(problem_for)
    app.not_found(problem_for)

    def caller() -> Caller:
        return Caller.from_claims(
            app.current_event.request_context.authorizer.claims or {}
        )

    @app.post(
        "/claims",
        operation_id="openClaim",
        summary="Open a Claim, assigned to the caller",
        status_code=HTTPStatus.CREATED,
        responses=_responses(created=OpenedClaim, problems=[409, 413, 422]),
    )
    def open_claim(
        request: Annotated[OpenClaimRequest, Body()],
        idempotency_key: Annotated[
            str,
            Header(
                alias="Idempotency-Key",
                min_length=16,
                max_length=128,
                description="A random value per Claim; send the same one to retry.",
            ),
        ],
    ) -> Response[OpenedClaim]:
        me = caller()
        opened: list[Claim] = []

        def run() -> UUID:
            claim = runner.run(
                use_cases.open_claim(_to_command(request, me, idempotency_key))
            )
            opened.append(claim)
            return claim.id

        claim_id = open_once(
            caller=me.id,
            key=idempotency_key,
            body=request.model_dump(mode="json"),
            context=app.lambda_context,
            open_claim=run,
        )
        annotate(claim_id=claim_id)
        # A retry gets the Claim as it is now.
        claim = opened[0] if opened else _get(me, claim_id)
        return Response(
            status_code=HTTPStatus.CREATED,
            content_type="application/json",
            body=OpenedClaim(
                **_summary_of(claim).model_dump(), upload=_grant_for(claim)
            ),
            headers={"Location": f"/api/claims/{claim_id}"},
        )

    @app.get(
        "/claims",
        operation_id="listClaims",
        summary="The caller's own Claims, newest first",
        responses=_responses(ok=ClaimPage, problems=[422]),
    )
    def list_claims(
        cursor: Annotated[
            str | None, Query(max_length=64, description="`next_cursor` of a page")
        ] = None,
        limit: Annotated[int, Query(ge=1, le=_LARGEST_PAGE)] = _PAGE_SIZE,
    ) -> ClaimPage:
        page = runner.run(
            use_cases.list_claims(
                ClaimPageRequest(caller=caller().id, cursor=cursor, limit=limit)
            )
        )
        return ClaimPage(
            claims=[_summary_of(claim) for claim in page.claims],
            next_cursor=page.next_cursor,
        )

    @app.get(
        "/claims/<claim_id>",
        operation_id="getClaim",
        summary="One of the caller's own Claims, with its fields",
        responses=_responses(ok=ClaimDetail, problems=[404, 422]),
    )
    def get_claim(claim_id: Annotated[UUID, Path()]) -> ClaimDetail:
        annotate(claim_id=claim_id)
        detail = runner.run(
            use_cases.get_claim_detail(
                ClaimRequest(caller=caller().id, claim_id=ClaimId(claim_id))
            )
        )
        return _to_detail(detail)

    @app.post(
        "/claims/<claim_id>/review",
        operation_id="submitReview",
        summary="Submit the Review of a Claim that awaits it",
        responses=_responses(ok=ClaimSummary, problems=[404, 409, 413, 422]),
    )
    def submit_review(
        claim_id: Annotated[UUID, Path()],
        request: Annotated[SubmitReviewRequest, Body()],
    ) -> ClaimSummary:
        annotate(claim_id=claim_id)
        submitted = runner.run(
            use_cases.submit_review(
                ReviewSubmission(
                    caller=caller().id,
                    claim_id=ClaimId(claim_id),
                    decisions=_to_decisions(request),
                )
            )
        )
        _report(submitted)
        return _summary_of(submitted.claim)

    def _get(me: Caller, claim_id: UUID) -> Claim:
        return runner.run(
            use_cases.get_claim(ClaimRequest(caller=me.id, claim_id=ClaimId(claim_id)))
        )

    def _grant_for(claim: Claim) -> UploadGrant | None:
        # Signed for every answer, never stored: a retry may come after the first
        # grant ran out, and it is for the same upload.
        if claim.current_upload_id is None:
            return None
        annotate(upload_id=claim.current_upload_id)
        grant = runner.run(
            use_cases.grant_upload(
                Upload(claim_id=claim.id, id=claim.current_upload_id)
            )
        )
        return UploadGrant(
            upload_id=grant.upload_id,
            url=grant.url,
            fields=dict(grant.fields),
            expires_at=grant.expires_at,
        )

    return app


def _to_command(
    request: OpenClaimByFormRequest | OpenClaimByUploadRequest,
    me: Caller,
    idempotency_key: str,
) -> OpenClaimByForm | OpenClaimByUpload:
    match request:
        case OpenClaimByFormRequest():
            return OpenClaimByForm(
                caller=me.id,
                caller_name=me.display_name,
                idempotency_key=idempotency_key,
                policy_number=request.policy_number,
                date_of_loss=request.date_of_loss,
                region=request.region,
            )
        case OpenClaimByUploadRequest():
            return OpenClaimByUpload(
                caller=me.id,
                caller_name=me.display_name,
                idempotency_key=idempotency_key,
            )


def _to_decisions(request: SubmitReviewRequest) -> tuple[FieldDecision, ...]:
    return tuple(
        FieldDecision(
            key=FieldKey(key),
            correction=decision.value
            if isinstance(decision, CorrectFieldRequest)
            else None,
        )
        for key, decision in request.fields.items()
    )


def _report(submitted: SubmittedReview) -> None:
    if submitted.signal_failure is None:
        return
    # Names only: what Step Functions says about a token may quote it.
    _log.error(
        "review signal failed",
        extra={
            "claim_id": str(submitted.claim.id),
            "error_category": category_of(submitted.signal_failure),
            "error_leaf": type(submitted.signal_failure).__name__,
        },
    )


def _to_detail(known: KnownClaim) -> ClaimDetail:
    return ClaimDetail(
        **_summary_of(known.claim).model_dump(),
        fields=[_to_field(value) for value in known.fields],
        reviewed=[
            ReviewedField(
                field=field.key.value, decision=field.decision.value, value=field.value
            )
            for field in known.reviewed
        ],
        required_fields=[key.value for key in FieldKey if key in REQUIRED_FIELDS],
        warnings=[
            ClaimWarning(
                check=warning.check.value, fields=[key.value for key in warning.fields]
            )
            for warning in known.warnings
        ],
        extraction_failure=None if known.failure is None else known.failure.value,
        document=None
        if known.document is None
        else DocumentLink(url=known.document.url, expires_at=known.document.expires_at),
    )


def _to_field(value: FieldValue) -> ClaimField:
    return ClaimField(
        field=value.key.value,
        origin=value.origin.value,
        raw=value.raw,
        normalised=value.normalised,
        confidence=None if value.confidence is None else float(value.confidence),
        boxes=[
            PageBox(
                page=box.page,
                left=box.left,
                top=box.top,
                width=box.width,
                height=box.height,
            )
            for box in value.boxes
        ],
    )


def _summary_of(claim: Claim) -> ClaimSummary:
    return ClaimSummary(
        claim_id=claim.id,
        claim_number=str(claim.number),
        state=claim.state.value,
        opened_by=claim.opened_via.value,
        opened_at=claim.opened_at,
        policyholder_name=claim.policyholder_name,
    )


def _responses(
    *,
    problems: list[int],
    ok: type[ClaimPage | ClaimDetail | ClaimSummary] | None = None,
    created: type[OpenedClaim] | None = None,
) -> dict[int, OpenAPIResponse]:
    success: dict[int, OpenAPIResponse] = {
        status: {
            "description": HTTPStatus(status).phrase,
            "content": {"application/json": {"model": model}},
        }
        for status, model in ((200, ok), (201, created))
        if model is not None
    }
    failure: dict[int, OpenAPIResponse] = {
        status: {
            "description": HTTPStatus(status).phrase,
            "content": {PROBLEM_JSON: {"model": Problem}},
        }
        for status in [*problems, *_ANY_ROUTE]
    }
    return {**success, **failure}
