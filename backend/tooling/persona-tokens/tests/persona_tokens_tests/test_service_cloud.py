"""The deployed service refuses everyone who isn't a developer on the site (#145).

Run it by hand with `mise run //backend/tooling/persona-tokens:test:cloud`. Needs the
applied foundation, dev-tools and web stacks, the users of
`mise run //infra:users:evals-adjuster` and `//infra:users:personas`, and credentials
that may read SSM parameters and call cognito-idp:AdminInitiateAuth on the pool.

No test here gets a token: that takes a sign-in on the site itself, which the site's
own browser test makes.
"""

import json
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import boto3
import pytest

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient

pytestmark = pytest.mark.cloud

# No setting for another one: the service exists only here.
PREFIX = "/aip-c01-capstone/dev"


@dataclass(frozen=True, slots=True, kw_only=True)
class SignedIn:
    """A user's ID token; pytest prints a failed test's arguments, so it's hidden."""

    token: str = field(repr=False)


def _parameter(ssm: SSMClient, key: str) -> str:
    response = ssm.get_parameter(Name=f"{PREFIX}/{key}", WithDecryption=True)
    return response["Parameter"].get("Value", "")


def _sign_in(username: str, *, stored_in: str) -> SignedIn:
    session = boto3.session.Session()
    ssm = session.client("ssm")
    response = session.client("cognito-idp").admin_initiate_auth(
        UserPoolId=_parameter(ssm, "foundation/user-pool-id"),
        ClientId=_parameter(ssm, "foundation/machine-client-id"),
        AuthFlow="ADMIN_USER_PASSWORD_AUTH",
        AuthParameters={"USERNAME": username, "PASSWORD": _parameter(ssm, stored_in)},
    )
    return SignedIn(token=response["AuthenticationResult"].get("IdToken", ""))


def _ask(user: SignedIn | None) -> tuple[int, dict[str, Any]]:
    """Ask for the Admin's token the way the site does, through CloudFront."""
    ssm = boto3.session.Session().client("ssm")
    headers = {"Content-Type": "application/json"}
    if user is not None:
        headers["Authorization"] = user.token
    request = Request(  # noqa: S310 -- the deployed site (expires 2027-12-31)
        f"{_parameter(ssm, 'web/site-url')}/dev-tools/persona-token",
        method="POST",
        headers=headers,
        data=json.dumps({"persona_id": "admin"}).encode(),
    )
    try:
        response = urlopen(request, timeout=30)  # noqa: S310 -- as above (expires 2027-12-31)
    except HTTPError as error:
        response = error
    with response:
        body = json.loads(response.read())
        # Pytest prints what it compares, so a token must not get that far.
        got_a_token = body.pop("id_token", None) is not None
        assert not got_a_token
        return response.status or 0, body


def test_without_a_token_the_gateway_refuses() -> None:
    """The function never runs, so nobody can wake it for free."""
    status, problem = _ask(None)

    assert (status, problem["type"]) == (HTTPStatus.UNAUTHORIZED, "Forbidden")


@pytest.mark.parametrize(
    ("username", "stored_in"),
    [
        pytest.param("evals-adjuster", "evals/adjuster-password", id="an Adjuster"),
        # Otherwise one Persona's token would be enough to become all of them.
        pytest.param("persona-admin", "personas/admin/password", id="a Persona"),
    ],
)
def test_a_real_token_of_anyone_else_is_refused(username: str, stored_in: str) -> None:
    """Both tokens are valid, so only the function's own checks stand in the way."""
    status, problem = _ask(_sign_in(username, stored_in=stored_in))

    assert (status, problem["type"]) == (HTTPStatus.FORBIDDEN, "Forbidden")
