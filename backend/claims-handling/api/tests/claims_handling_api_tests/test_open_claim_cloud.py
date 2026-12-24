"""An Adjuster opens a Claim on the deployed site's own origin (#109).

Run it with `mise run //backend/claims-handling/api:test:cloud`. Needs the applied
foundation, claims-handling and web stacks, the evals user
(`mise run //infra:users:evals-adjuster`), and credentials that may read SSM
parameters and call cognito-idp:AdminInitiateAuth on the pool. Each run leaves one
Claim, assigned to the evals user.
"""

import os
from typing import TYPE_CHECKING

import boto3
import pytest

from .http_journey import (
    HttpClient,
    open_a_claim_and_find_it,
    refuses_a_request_without_a_token,
)

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient

pytestmark = pytest.mark.cloud

ENVIRONMENT = os.environ.get("CLAIMS_HANDLING_TEST_ENVIRONMENT", "dev")
PREFIX = f"/aip-c01-capstone/{ENVIRONMENT}"


def _parameter(ssm: SSMClient, key: str) -> str:
    response = ssm.get_parameter(Name=f"{PREFIX}/{key}", WithDecryption=True)
    return response["Parameter"].get("Value", "")


@pytest.fixture
def ssm() -> SSMClient:
    """Reads what the stacks published."""
    return boto3.session.Session().client("ssm")


@pytest.fixture
def base_url(ssm: SSMClient) -> str:
    """The API as a browser reaches it: through the site's CloudFront."""
    return f"{_parameter(ssm, 'web/site-url')}/api"


@pytest.fixture
def token(ssm: SSMClient) -> str:
    """An ID token of the evals user, an ordinary Adjuster."""
    response = (
        boto3.session.Session()
        .client("cognito-idp")
        .admin_initiate_auth(
            UserPoolId=_parameter(ssm, "foundation/user-pool-id"),
            ClientId=_parameter(ssm, "foundation/machine-client-id"),
            AuthFlow="ADMIN_USER_PASSWORD_AUTH",
            AuthParameters={
                "USERNAME": "evals-adjuster",
                "PASSWORD": _parameter(ssm, "evals/adjuster-password"),
            },
        )
    )
    return response["AuthenticationResult"].get("IdToken", "")


def test_an_adjuster_opens_a_claim_and_finds_it(base_url: str, token: str) -> None:
    """Every part of the slice, deployed: CloudFront, gateway, Lambda and Aurora."""
    open_a_claim_and_find_it(HttpClient(base_url=base_url, token=token))


def test_nobody_gets_in_without_a_token(base_url: str) -> None:
    """The site's origin is public, and so is this path."""
    refuses_a_request_without_a_token(base_url)
