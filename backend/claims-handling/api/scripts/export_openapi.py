"""Write the OpenAPI document of the API's routes to ``contracts/openapi/api.json``.

Run by this package's ``gen`` task. The document lives with the contracts, not
here, because it is what others read: the gateway, the web client and the
compatibility check. Output is deterministic, so ``//:gen-check`` sees drift only
when a route or a model changed.
"""

import json
from pathlib import Path
from typing import Any

import boto3
from aws_lambda_powertools.utilities.idempotency import DynamoDBPersistenceLayer

from capstone_platform import HandlerRunner
from claims_handling.adapters import (
    InMemoryClaims,
    InMemoryDocumentLinks,
    InMemoryMetrics,
    InMemoryReviewSignals,
    InMemorySettlementSheets,
    SystemClock,
    Uuid7Ids,
)
from claims_handling.adapters.s3 import S3UploadGrants
from claims_handling.application import (
    AttachProofOfLoss,
    GetClaim,
    GetClaimDetail,
    GetSettlementSheet,
    GrantUpload,
    ListClaims,
    OpenClaim,
    ReplaceSettlementSheet,
    SubmitReview,
)
from claims_handling_api.app import UseCases, create_app
from claims_handling_api.create_once import CreateOnce

_TARGET = (
    Path(__file__).resolve().parents[3] / "shared" / "contracts" / "openapi/api.json"
)


def main() -> None:
    """Build the routes over fakes, which generating never calls, and dump them."""
    claims = InMemoryClaims()
    sheets = InMemorySettlementSheets(claims)
    # Named here, so generating never looks for real credentials.
    session = boto3.session.Session(
        region_name="us-east-1",
        aws_access_key_id="unused",
        aws_secret_access_key="unused",  # noqa: S106 -- a placeholder (expires 2027-12-31)
    )
    app = create_app(
        use_cases=UseCases(
            open_claim=OpenClaim(claims=claims, clock=SystemClock(), ids=Uuid7Ids()),
            grant_upload=GrantUpload(
                grants=S3UploadGrants(
                    client=session.client("s3"), bucket="never-called"
                ),
                clock=SystemClock(),
            ),
            get_claim=GetClaim(claims=claims),
            get_claim_detail=GetClaimDetail(
                claims=claims, links=InMemoryDocumentLinks(), clock=SystemClock()
            ),
            list_claims=ListClaims(claims=claims),
            submit_review=SubmitReview(
                claims=claims,
                signals=InMemoryReviewSignals(),
                metrics=InMemoryMetrics(),
                clock=SystemClock(),
            ),
            attach_proof_of_loss=AttachProofOfLoss(
                claims=claims,
                signals=InMemoryReviewSignals(),
                metrics=InMemoryMetrics(),
                clock=SystemClock(),
                ids=Uuid7Ids(),
            ),
            get_settlement_sheet=GetSettlementSheet(claims=claims, sheets=sheets),
            replace_settlement_sheet=ReplaceSettlementSheet(
                claims=claims, sheets=sheets, clock=SystemClock()
            ),
        ),
        create_once=CreateOnce(
            store=DynamoDBPersistenceLayer(
                table_name="never-called",
                boto3_client=session.client("dynamodb"),
            )
        ),
        runner=HandlerRunner(max_workers=1),
    )
    document = json.loads(
        app.get_openapi_json_schema(
            title="Claims Handling API",
            version="1",
            description="Open and work flood Claims. Every error is RFC 9457 problem "
            "details whose `type` is the error's category.",
        )
    )
    _describe_500_as_a_problem(document)
    _drop_unused_schemas(document)
    _TARGET.parent.mkdir(exist_ok=True)
    _TARGET.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")


def _describe_500_as_a_problem(document: dict[str, Any]) -> None:
    # Powertools overwrites the declared 500 with its own shape, which
    # `problem_for` never lets out. Every failure has the same body, so copy one.
    for path in document["paths"].values():
        for operation in path.values():
            answers = operation["responses"]
            answers["500"] = {**answers["502"], "description": "Internal Server Error"}


def _drop_unused_schemas(document: dict[str, Any]) -> None:
    # Powertools adds the shapes of its own errors, which this API never returns.
    schemas = document["components"]["schemas"]
    while unused := [
        name
        for name in schemas
        if f'"#/components/schemas/{name}"' not in json.dumps(document)
    ]:
        for name in unused:
            del schemas[name]


if __name__ == "__main__":
    main()
