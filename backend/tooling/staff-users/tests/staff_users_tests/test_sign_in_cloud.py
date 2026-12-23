"""The deployed sign-in and site work together (#108).

Run it with `mise run //backend/tooling/staff-users:test:cloud`. Needs the
applied foundation and web stacks, a published site and the evals user
(`mise run //infra:users:evals-adjuster`), and credentials that may read SSM
parameters and call cognito-idp:AdminInitiateAuth on the pool.
"""

import base64
import json
import os
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, override
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

import boto3
import pytest

if TYPE_CHECKING:
    from email.message import Message
    from typing import IO

    from types_boto3_ssm import SSMClient

pytestmark = pytest.mark.cloud

ENVIRONMENT = os.environ.get("STAFF_USERS_TEST_ENVIRONMENT", "dev")
PREFIX = f"/aip-c01-capstone/{ENVIRONMENT}"


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    """An HTTP response, whatever its status."""

    status: int
    headers: Message
    body: str


class _NoRedirect(HTTPRedirectHandler):
    """Makes urllib return a redirect instead of following it."""

    @override
    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: Message,
        newurl: str,
    ) -> None:
        return None


def _get(url: str) -> Answer:
    try:
        response = build_opener(_NoRedirect).open(url, timeout=30)
    except HTTPError as error:
        response = error
    with response:
        return Answer(
            status=response.status or 0,
            headers=response.headers,
            body=response.read().decode(),
        )


def _claims(jwt: str) -> dict[str, Any]:
    payload = jwt.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


def _parameter(ssm: SSMClient, key: str) -> str:
    response = ssm.get_parameter(Name=f"{PREFIX}/{key}", WithDecryption=True)
    return response["Parameter"].get("Value", "")


@pytest.fixture
def ssm() -> SSMClient:
    """Reads what the stacks published."""
    return boto3.session.Session().client("ssm")


@pytest.fixture
def site_url(ssm: SSMClient) -> str:
    """The deployed site, without a trailing slash."""
    return _parameter(ssm, "web/site-url")


def test_the_evals_user_signs_in_as_an_ordinary_adjuster(ssm: SSMClient) -> None:
    """The API trusts these claims, so the real token must carry them."""
    client_id = _parameter(ssm, "foundation/machine-client-id")
    response = (
        boto3.session.Session()
        .client("cognito-idp")
        .admin_initiate_auth(
            UserPoolId=_parameter(ssm, "foundation/user-pool-id"),
            ClientId=client_id,
            AuthFlow="ADMIN_USER_PASSWORD_AUTH",
            AuthParameters={
                "USERNAME": "evals-adjuster",
                "PASSWORD": _parameter(ssm, "evals/adjuster-password"),
            },
        )
    )

    claims = _claims(response["AuthenticationResult"].get("IdToken", ""))
    assert claims["cognito:groups"] == ["adjuster"]
    assert claims["custom:region"] == "FL"
    assert claims["aud"] == client_id
    assert claims["iss"] == _parameter(ssm, "foundation/issuer")


@pytest.mark.parametrize("path", ["/", "/portfolio"])
def test_the_site_serves_the_app_on_every_route(site_url: str, path: str) -> None:
    """A reload on a route has no file behind it; the edge rewrite must answer."""
    answer = _get(f"{site_url}{path}")

    assert answer.status == HTTPStatus.OK
    assert '<div id="root">' in answer.body
    policy = answer.headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy
    assert "AUTH_ORIGINS" not in policy
    assert answer.headers["X-Content-Type-Options"] == "nosniff"
    assert "max-age=" in answer.headers["Strict-Transport-Security"]


def test_a_missing_file_is_an_error_not_the_app(site_url: str) -> None:
    """A distribution-wide fallback would do this to the API's 404s as well."""
    assert _get(f"{site_url}/assets/missing.js").status in {
        HTTPStatus.FORBIDDEN,
        HTTPStatus.NOT_FOUND,
    }


def test_managed_login_accepts_the_deployed_site(ssm: SSMClient, site_url: str) -> None:
    """Fails until the site's origin is in the foundation stack's `web_origins`."""
    config = json.loads(_get(f"{site_url}/config.json").body)["cognito"]
    assert config["userPoolClientId"] == _parameter(ssm, "foundation/web-client-id")

    query = urlencode(
        {
            "client_id": config["userPoolClientId"],
            "response_type": "code",
            "scope": "openid email profile",
            "redirect_uri": f"{site_url}/",
            "code_challenge": "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
            "code_challenge_method": "S256",
        }
    )
    answer = _get(f"https://{config['domain']}/oauth2/authorize?{query}")

    # Cognito redirects to /login, or to /error for an unknown callback URL.
    assert answer.status == HTTPStatus.FOUND
    assert "/login?" in answer.headers["Location"]
