"""The API as deployed, on Floci: the built zip behind the gateway's own body.

The body comes from the module the stack uses and the token from a real sign-in,
so this covers what the handler tests can't: the import, the authorizer, the
packaging and the settings.
"""

import asyncio
import json
import secrets
import subprocess
import uuid
from datetime import UTC, datetime
from http import HTTPMethod, HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING

import boto3
import pytest

from capstone_platform.migrations import apply_migrations, load_migrations
from capstone_platform.named_queries import load_queries
from claims_handling.adapters.postgres import (
    MIGRATIONS,
    QUERIES,
    DatabaseAddress,
    PostgresClaims,
    connect,
)
from claims_handling.application import ExtractionFailure
from claims_handling.domain import Reading

from .extraction import let_extraction_fail, let_extraction_finish
from .http_journey import (
    HttpClient,
    attach_document,
    open_a_claim_and_find_it,
    refuses_a_request_without_a_token,
    review_by_hand,
    save_and_reload_a_sheet,
    submit_review,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from conftest import AuroraDatabase

pytestmark = pytest.mark.integration

_REPO = Path(__file__).resolve().parents[5]
_ZIP = Path(__file__).resolve().parents[2] / "dist/claims-handling-api-local.zip"
# Of a user that exists only in Floci. The suffix meets the password policy.
_PASSWORD = f"{secrets.token_urlsafe(16)}aA1!"


class _Pool:
    """A user pool set up as the foundation stack does, as far as sign-in goes."""

    def __init__(self, name: str) -> None:
        self._cognito = boto3.session.Session().client("cognito-idp")
        pool = self._cognito.create_user_pool(PoolName=name)["UserPool"]
        self._id = pool.get("Id", "")
        self.arn = pool.get("Arn", "")
        client = self._cognito.create_user_pool_client(
            UserPoolId=self._id,
            ClientName="machine",
            ExplicitAuthFlows=["ALLOW_ADMIN_USER_PASSWORD_AUTH"],
        )
        self._client_id = client["UserPoolClient"].get("ClientId", "")

    def sign_in_as(self, username: str, *, role: str) -> str:
        """Create a user with ``role`` and return its ID token."""
        self._cognito.create_group(UserPoolId=self._id, GroupName=role)
        self._cognito.admin_create_user(
            UserPoolId=self._id,
            Username=username,
            UserAttributes=[
                {"Name": "email", "Value": f"{username}@example.com"},
                {"Name": "name", "Value": username.title()},
            ],
            MessageAction="SUPPRESS",
        )
        self._cognito.admin_set_user_password(
            UserPoolId=self._id, Username=username, Password=_PASSWORD, Permanent=True
        )
        self._cognito.admin_add_user_to_group(
            UserPoolId=self._id, Username=username, GroupName=role
        )
        signed_in = self._cognito.admin_initiate_auth(
            UserPoolId=self._id,
            ClientId=self._client_id,
            AuthFlow="ADMIN_USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": username, "PASSWORD": _PASSWORD},
        )
        return signed_in["AuthenticationResult"].get("IdToken", "")


@pytest.fixture
def pool(floci: str, resource_name: str) -> _Pool:  # noqa: ARG001 -- points boto3 at Floci (expires 2027-12-31)
    """An empty user pool."""
    return _Pool(resource_name)


@pytest.fixture
def claims(aurora_database: AuroraDatabase) -> PostgresClaims:
    """The Claims of a migrated, empty database, as the pipeline reaches them."""
    database = connect(
        boto3.session.Session(),
        DatabaseAddress(
            cluster_arn=aurora_database.cluster_arn,
            secret_arn=aurora_database.secret_arn,
            name=aurora_database.name,
        ),
        concurrency=1,
    )
    asyncio.run(
        apply_migrations(
            database, load_migrations(MIGRATIONS), now=lambda: datetime.now(UTC)
        )
    )
    return PostgresClaims(database=database, queries=load_queries(QUERIES))


@pytest.fixture
def function_arn(
    aurora_database: AuroraDatabase,
    claims: PostgresClaims,  # noqa: ARG001 -- migrates the database (expires 2027-12-31)
    resource_name: str,
) -> Generator[str]:
    """The API Lambda from the built zip."""
    session = boto3.session.Session()
    session.client("dynamodb").create_table(
        TableName=resource_name,
        AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        BillingMode="PAY_PER_REQUEST",
    )
    functions = session.client("lambda")
    created = functions.create_function(
        FunctionName=resource_name,
        Runtime="python3.14",
        Role="arn:aws:iam::000000000000:role/floci-does-not-check",
        Handler="claims_handling_api.handler.handler",
        Code={"ZipFile": _ZIP.read_bytes()},
        Timeout=28,
        MemorySize=512,
        Environment={
            "Variables": {
                "CLAIMS_HANDLING_DATABASE_CLUSTER_ARN": aurora_database.cluster_arn,
                "CLAIMS_HANDLING_DATABASE_SECRET_ARN": aurora_database.secret_arn,
                "CLAIMS_HANDLING_DATABASE_NAME": aurora_database.name,
                "CLAIMS_HANDLING_IDEMPOTENCY_TABLE": resource_name,
                "CLAIMS_HANDLING_INTAKE_BUCKET": resource_name,
            }
        },
    )
    yield created["FunctionArn"]
    # Floci keeps a function's container until the function is gone.
    functions.delete_function(FunctionName=resource_name)


@pytest.fixture
def base_url(floci: str, function_arn: str, pool: _Pool, tmp_path: Path) -> str:
    """The deployed REST API's stage."""
    gateway = boto3.session.Session().client("apigateway")
    body = _render_body(tmp_path, function_arn=function_arn, user_pool_arn=pool.arn)
    api_id = gateway.import_rest_api(body=body)["id"]
    gateway.create_deployment(restApiId=api_id, stageName="api")
    return f"{floci}/restapis/{api_id}/api/_user_request_"


def _render_body(workdir: Path, *, function_arn: str, user_pool_arn: str) -> bytes:
    # The module has no provider, so this downloads nothing and calls nothing.
    document = _REPO / "backend/shared/contracts/openapi/api.json"
    root = {
        "module": {
            "body": {
                "source": str(_REPO / "infra/modules/rest-api-body"),
                "document": f'${{file("{document}")}}',
                "function_arn": function_arn,
                "user_pool_arn": user_pool_arn,
                "region": "us-east-1",
            }
        },
        "output": {"json": {"value": "${module.body.json}"}},
    }
    (workdir / "main.tf.json").write_text(json.dumps(root))
    for command in (["init"], ["apply", "-auto-approve"]):
        subprocess.run(  # noqa: S603 -- fixed argv, no shell (expires 2027-12-31)
            ["tofu", *command, "-input=false"],  # noqa: S607 -- mise's pinned tofu (expires 2027-12-31)
            cwd=workdir,
            check=True,
            capture_output=True,
        )
    state = json.loads((workdir / "terraform.tfstate").read_text())
    return str(state["outputs"]["json"]["value"]).encode()


def test_an_adjuster_opens_a_claim_and_finds_it(base_url: str, pool: _Pool) -> None:
    """The one journey this slice is about, over HTTP."""
    dana = HttpClient(base_url=base_url, token=pool.sign_in_as("dana", role="adjuster"))

    open_a_claim_and_find_it(dana)


def test_an_adjuster_reviews_a_claim_by_hand_and_fills_in_its_sheet(
    base_url: str, pool: _Pool, claims: PostgresClaims
) -> None:
    """Its token is of no run, so this also shows that the Review stands without one.

    The pipeline's own test covers a run that is told.
    """
    dana = HttpClient(base_url=base_url, token=pool.sign_in_as("dana", role="adjuster"))
    opened = dana.open_claim(key=str(uuid.uuid4()), body={"opened_by": "upload"})
    let_extraction_fail(claims, opened.json, failure=ExtractionFailure.NOT_A_PDF)

    review_by_hand(dana, opened.json["claim_id"], failure="not_a_pdf")
    save_and_reload_a_sheet(dana, opened.json["claim_id"])


def test_a_flawed_sworn_statement_is_warned_of_before_and_after_the_review(
    base_url: str, pool: _Pool, claims: PostgresClaims
) -> None:
    """Never stored, so both answers come from the fields as Postgres gives them."""
    dana = HttpClient(base_url=base_url, token=pool.sign_in_as("dana", role="adjuster"))
    sound = {
        "policy_number": "TX87654321",
        "policyholder_name": "Marisol Vance",
        "property_state": "TX",
        "date_of_loss": "04/29/2026",
        "net_amount_claimed": "$60,790.55",
        "signature_present": "true",
        "date_signed": "06/28/2026",
    }
    late = {"check": "signed_late", "fields": ["date_signed", "date_of_loss"]}
    unsigned = {"check": "unsigned", "fields": ["signature_present"]}
    undated = {"check": "undated", "fields": ["date_signed"]}

    for flaw, expected in (
        ({}, []),
        ({"date_signed": "07/12/2026"}, [late]),
        ({"signature_present": "false"}, [unsigned]),
        ({"date_signed": ""}, [undated]),
    ):
        opened = dana.open_claim(key=str(uuid.uuid4()), body={"opened_by": "upload"})
        let_extraction_finish(
            claims,
            opened.json,
            {
                key: Reading(raw=raw, confidence=None)
                for key, raw in {**sound, **flaw}.items()
            },
        )
        claim_id = opened.json["claim_id"]

        before = dana.send(HTTPMethod.GET, f"/claims/{claim_id}").json
        submitted = submit_review(dana, claim_id, {})
        after = dana.send(HTTPMethod.GET, f"/claims/{claim_id}").json

        assert submitted.status == HTTPStatus.OK, submitted.json
        assert (before["state"], after["state"]) == ("awaiting_review", "reviewed")
        assert before["warnings"] == after["warnings"] == expected


def test_an_adjuster_replaces_a_document_until_the_review(
    base_url: str, pool: _Pool, claims: PostgresClaims
) -> None:
    """The route is in the gateway, and Postgres keeps count of what is current."""
    dana = HttpClient(base_url=base_url, token=pool.sign_in_as("dana", role="adjuster"))
    claim_id = dana.open_claim(key=str(uuid.uuid4())).json["claim_id"]
    first = attach_document(dana, claim_id)
    let_extraction_fail(
        claims,
        {"claim_id": claim_id, "upload": first},
        failure=ExtractionFailure.NOT_A_PDF,
    )

    second = attach_document(dana, claim_id)

    assert second["upload_id"] != first["upload_id"]
    let_extraction_fail(
        claims,
        {"claim_id": claim_id, "upload": second},
        failure=ExtractionFailure.NOT_A_PDF,
    )
    submitted = submit_review(
        dana,
        claim_id,
        {"policyholder_name": "Marisol Vance", "net_amount_claimed": "1"},
    )
    assert submitted.status == HTTPStatus.OK, submitted.json
    refused = dana.send(
        HTTPMethod.POST, f"/claims/{claim_id}/proof-of-loss", key=str(uuid.uuid4())
    )
    assert (refused.status, refused.json["type"]) == (409, "Conflict")


def test_the_gateway_and_the_function_refuse_in_the_same_shape(
    base_url: str, pool: _Pool
) -> None:
    """A client reads one kind of error, whoever answered."""
    supervisor = HttpClient(
        base_url=base_url, token=pool.sign_in_as("sam", role="claims-supervisor")
    )

    refuses_a_request_without_a_token(base_url)
    refused = supervisor.send(HTTPMethod.GET, f"/claims/{uuid.uuid7()}")

    assert refused.status == HTTPStatus.FORBIDDEN
    assert refused.content_type == "application/problem+json"
    assert refused.json["type"] == "Forbidden"
