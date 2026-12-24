"""The routes: HTTP in, one use case, HTTP out. The OpenAPI document is their mirror."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Annotated, Any
from uuid import UUID  # noqa: TC003 -- the resolver reads it at runtime (expires 2027-12-31)

from aws_lambda_powertools.event_handler import APIGatewayRestResolver, Response
from aws_lambda_powertools.event_handler.openapi.params import Body, Header, Path, Query

from claims_handling.application import (
    AdjusterId,
    ClaimId,
    ClaimPageRequest,
    ClaimRequest,
    OpenClaimByForm,
)
from claims_handling_api.problems import PROBLEM_JSON, problem_for
from contracts.claims_handling.api import (
    ClaimPage,
    ClaimSummary,
    OpenClaimByFormRequest,
    Problem,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aws_lambda_powertools.event_handler.openapi.types import OpenAPIResponse

    from capstone_platform import HandlerRunner
    from claims_handling.application import Claim, GetClaim, ListClaims, OpenClaim
    from claims_handling_api.open_once import OpenOnce

_PAGE_SIZE = 50
_LARGEST_PAGE = 100
# The failures every route can answer with.
_ANY_ROUTE = (403, 500, 502, 503)


@dataclass(frozen=True, slots=True, kw_only=True)
class UseCases:
    """Everything the routes can run."""

    open_claim: OpenClaim
    get_claim: GetClaim
    list_claims: ListClaims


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
        responses=_responses(created=ClaimSummary, problems=[409, 413, 422]),
    )
    def open_claim(
        request: Annotated[OpenClaimByFormRequest, Body()],
        idempotency_key: Annotated[
            str,
            Header(
                alias="Idempotency-Key",
                min_length=16,
                max_length=128,
                description="A random value per Claim; send the same one to retry.",
            ),
        ],
    ) -> Response[ClaimSummary]:
        me = caller()
        opened: list[Claim] = []

        def run() -> UUID:
            claim = runner.run(
                use_cases.open_claim(
                    OpenClaimByForm(
                        caller=me.id,
                        caller_name=me.display_name,
                        idempotency_key=idempotency_key,
                        policy_number=request.policy_number,
                        date_of_loss=request.date_of_loss,
                        region=request.region,
                    )
                )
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
        # A retry gets the Claim as it is now.
        claim = opened[0] if opened else _get(me, claim_id)
        return Response(
            status_code=HTTPStatus.CREATED,
            content_type="application/json",
            body=_to_summary(claim),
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
            claims=[_to_summary(claim) for claim in page.claims],
            next_cursor=page.next_cursor,
        )

    @app.get(
        "/claims/<claim_id>",
        operation_id="getClaim",
        summary="One of the caller's own Claims",
        responses=_responses(ok=ClaimSummary, problems=[404, 422]),
    )
    def get_claim(claim_id: Annotated[UUID, Path()]) -> ClaimSummary:
        return _to_summary(_get(caller(), claim_id))

    def _get(me: Caller, claim_id: UUID) -> Claim:
        return runner.run(
            use_cases.get_claim(ClaimRequest(caller=me.id, claim_id=ClaimId(claim_id)))
        )

    return app


def _to_summary(claim: Claim) -> ClaimSummary:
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
    ok: type[ClaimPage | ClaimSummary] | None = None,
    created: type[ClaimSummary] | None = None,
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
