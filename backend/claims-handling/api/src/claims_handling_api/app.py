"""The routes: HTTP in, one use case, HTTP out. The OpenAPI document is their mirror."""

import logging
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Annotated
from uuid import UUID  # noqa: TC003 -- the resolver reads it at runtime (expires 2027-12-31)

from aws_lambda_powertools.event_handler import APIGatewayRestResolver, Response
from aws_lambda_powertools.event_handler.openapi.params import Body, Header, Path, Query

from capstone_platform.tracing import annotate
from claims_handling.application import (
    ClaimId,
    ClaimPageRequest,
    ClaimRequest,
    Upload,
    UploadId,
)
from claims_handling_api.create_once import CreationRequest
from claims_handling_api.cursor import read_cursor, write_cursor
from claims_handling_api.mapping import (
    Caller,
    summary_of,
    to_command,
    to_detail,
    to_settlement,
    to_sheet_replacement,
    to_submission,
)
from claims_handling_api.problems import PROBLEM_JSON, category_of, problem_for
from contracts.claims_handling.api import (
    ClaimDetail,
    ClaimPage,
    ClaimSummary,
    OpenClaimRequest,
    OpenedClaim,
    Problem,
    ReplaceSettlementSheetRequest,
    Settlement,
    SubmitReviewRequest,
    UploadGrant,
)

if TYPE_CHECKING:
    from aws_lambda_powertools.event_handler.openapi.types import OpenAPIResponse

    from capstone_platform import HandlerRunner
    from claims_handling.application import (
        AttachProofOfLoss,
        Claim,
        ClaimsHandlingError,
        GetClaim,
        GetClaimDetail,
        GetSettlementSheet,
        GrantUpload,
        ListClaims,
        OpenClaim,
        ReplaceSettlementSheet,
        SubmitReview,
    )
    from claims_handling_api.create_once import CreateOnce

_PAGE_SIZE = 50
_LARGEST_PAGE = 100
# The failures every route can answer with.
_ANY_ROUTE = (403, 500, 502, 503)

_IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=16,
        max_length=128,
        description="A random value per request; send the same one to retry.",
    ),
]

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
    attach_proof_of_loss: AttachProofOfLoss
    get_settlement_sheet: GetSettlementSheet
    replace_settlement_sheet: ReplaceSettlementSheet


def create_app(
    *, use_cases: UseCases, create_once: CreateOnce, runner: HandlerRunner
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
        return _caller(app)

    @app.post(
        "/claims",
        operation_id="openClaim",
        summary="Open a Claim, assigned to the caller",
        status_code=HTTPStatus.CREATED,
        responses=_responses(created=OpenedClaim, problems=[409, 413, 422]),
    )
    def open_claim(
        request: Annotated[OpenClaimRequest, Body()],
        idempotency_key: _IdempotencyKey,
    ) -> Response[OpenedClaim]:
        me = caller()
        opened: list[Claim] = []

        def run() -> UUID:
            claim = runner.run(
                use_cases.open_claim(to_command(request, me, idempotency_key))
            )
            opened.append(claim)
            return claim.id

        claim_id = create_once(
            CreationRequest(
                operation="open-claim",
                caller=me.id,
                key=idempotency_key,
                body=request.model_dump(mode="json"),
            ),
            context=app.lambda_context,
            create=run,
        )
        annotate(claim_id=claim_id)
        # A retry gets the Claim as it is now.
        claim = opened[0] if opened else _get(me, claim_id)
        return Response(
            status_code=HTTPStatus.CREATED,
            content_type="application/json",
            body=OpenedClaim(
                **summary_of(claim).model_dump(),
                upload=_current_grant(claim, use_cases.grant_upload, runner),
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
                ClaimPageRequest(
                    caller=caller().id,
                    before=None if cursor is None else read_cursor(cursor),
                    limit=limit,
                )
            )
        )
        return ClaimPage(
            claims=[summary_of(claim) for claim in page.claims],
            next_cursor=None
            if page.next_before is None
            else write_cursor(page.next_before),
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
        return to_detail(detail)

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
                to_submission(request, caller=caller().id, claim_id=claim_id)
            )
        )
        _report(submitted.claim.id, submitted.signal_failure)
        return summary_of(submitted.claim)

    @app.post(
        "/claims/<claim_id>/proof-of-loss",
        operation_id="attachProofOfLoss",
        summary="Attach a Proof of Loss to a Claim, or replace the one it has",
        description="Allowed in `opened` and `awaiting_review`. The Claim is in "
        "`opened` until the document arrives, and any earlier one no longer counts.",
        status_code=HTTPStatus.CREATED,
        responses=_responses(created=UploadGrant, problems=[404, 409, 422]),
    )
    def attach_proof_of_loss(
        claim_id: Annotated[UUID, Path()], idempotency_key: _IdempotencyKey
    ) -> Response[UploadGrant]:
        annotate(claim_id=claim_id)
        me = caller()

        def run() -> UUID:
            attached = runner.run(
                use_cases.attach_proof_of_loss(
                    ClaimRequest(caller=me.id, claim_id=ClaimId(claim_id))
                )
            )
            _report(attached.upload.claim_id, *attached.signal_failures)
            return attached.upload.id

        upload_id = create_once(
            CreationRequest(
                operation="attach-proof-of-loss",
                caller=me.id,
                key=idempotency_key,
                body={"claim_id": str(claim_id)},
            ),
            context=app.lambda_context,
            create=run,
        )
        return Response(
            status_code=HTTPStatus.CREATED,
            content_type="application/json",
            body=_grant(
                Upload(claim_id=ClaimId(claim_id), id=UploadId(upload_id)),
                use_cases.grant_upload,
                runner,
            ),
        )

    def _get(me: Caller, claim_id: UUID) -> Claim:
        return runner.run(
            use_cases.get_claim(ClaimRequest(caller=me.id, claim_id=ClaimId(claim_id)))
        )

    _add_settlement_routes(app, use_cases=use_cases, runner=runner)
    return app


def _add_settlement_routes(
    app: APIGatewayRestResolver, *, use_cases: UseCases, runner: HandlerRunner
) -> None:
    @app.get(
        "/claims/<claim_id>/settlement",
        operation_id="getSettlement",
        summary="The settlement sheet of one of the caller's own Claims",
        responses=_responses(ok=Settlement, problems=[404, 422]),
    )
    def get_settlement(claim_id: Annotated[UUID, Path()]) -> Settlement:
        annotate(claim_id=claim_id)
        return to_settlement(
            runner.run(
                use_cases.get_settlement_sheet(
                    ClaimRequest(caller=_caller(app).id, claim_id=ClaimId(claim_id))
                )
            )
        )

    @app.put(
        "/claims/<claim_id>/settlement/sheet",
        operation_id="replaceSettlementSheet",
        summary="Replace the settlement sheet of a Reviewed Claim",
        description="Allowed in `reviewed` only. It needs the revision last seen.",
        responses=_responses(ok=Settlement, problems=[404, 409, 413, 422]),
    )
    def replace_settlement_sheet(
        claim_id: Annotated[UUID, Path()],
        request: Annotated[ReplaceSettlementSheetRequest, Body()],
    ) -> Settlement:
        annotate(claim_id=claim_id)
        return to_settlement(
            runner.run(
                use_cases.replace_settlement_sheet(
                    to_sheet_replacement(
                        request, caller=_caller(app).id, claim_id=claim_id
                    )
                )
            )
        )


def _caller(app: APIGatewayRestResolver) -> Caller:
    return Caller.from_claims(app.current_event.request_context.authorizer.claims or {})


def _current_grant(
    claim: Claim, grant_upload: GrantUpload, runner: HandlerRunner
) -> UploadGrant | None:
    if claim.current_upload_id is None:
        return None
    upload = Upload(claim_id=claim.id, id=claim.current_upload_id)
    return _grant(upload, grant_upload, runner)


def _grant(
    upload: Upload, grant_upload: GrantUpload, runner: HandlerRunner
) -> UploadGrant:
    # Signed for every answer, never stored: a retry may come after the first grant
    # ran out, and it is for the same upload.
    annotate(upload_id=upload.id)
    grant = runner.run(grant_upload(upload))
    return UploadGrant(
        upload_id=grant.upload_id,
        url=grant.url,
        fields=dict(grant.fields),
        expires_at=grant.expires_at,
    )


def _report(claim_id: ClaimId, *failures: ClaimsHandlingError | None) -> None:
    for failure in failures:
        if failure is None:
            continue
        # Names only: what Step Functions says about a token may quote it.
        _log.error(
            "review signal failed",
            extra={
                "claim_id": str(claim_id),
                "error_category": category_of(failure),
                "error_leaf": type(failure).__name__,
            },
        )


def _responses(
    *,
    problems: list[int],
    ok: type[ClaimPage | ClaimDetail | ClaimSummary | Settlement] | None = None,
    created: type[OpenedClaim | UploadGrant] | None = None,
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
