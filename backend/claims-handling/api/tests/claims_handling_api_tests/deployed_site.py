"""The deployed site, and the test users who sign in to it."""

import os
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import boto3

from .http_journey import HttpClient

if TYPE_CHECKING:
    from types_boto3_ssm import SSMClient

ENVIRONMENT = os.environ.get("CLAIMS_HANDLING_TEST_ENVIRONMENT", "dev")
PREFIX = f"/aip-c01-capstone/{ENVIRONMENT}"


def _parameter(ssm: SSMClient, key: str) -> str:
    response = ssm.get_parameter(Name=f"{PREFIX}/{key}", WithDecryption=True)
    return response["Parameter"].get("Value", "")


def base_url() -> str:
    """The API as a browser reaches it: through the site's CloudFront."""
    ssm = boto3.session.Session().client("ssm")
    return f"{_parameter(ssm, 'web/site-url')}/api"


def live_url() -> str:
    """The WebSocket as a browser reaches it: on the same origin as the API."""
    ssm = boto3.session.Session().client("ssm")
    site = _parameter(ssm, "web/site-url")
    return f"{site.replace('https://', 'wss://', 1)}/ws"


def intake_bucket() -> str:
    """Where uploads and Redacted Copies are; it's the first part of its host."""
    ssm = boto3.session.Session().client("ssm")
    host = urlsplit(_parameter(ssm, "claims-handling/upload-origin")).hostname or ""
    return host.partition(".")[0]


def sign_in(username: str, *, stored_in: str) -> HttpClient:
    """Sign a test user in; their password is in the SSM parameter ``stored_in``."""
    session = boto3.session.Session()
    ssm = session.client("ssm")
    response = session.client("cognito-idp").admin_initiate_auth(
        UserPoolId=_parameter(ssm, "foundation/user-pool-id"),
        ClientId=_parameter(ssm, "foundation/machine-client-id"),
        AuthFlow="ADMIN_USER_PASSWORD_AUTH",
        AuthParameters={"USERNAME": username, "PASSWORD": _parameter(ssm, stored_in)},
    )
    return HttpClient(
        base_url=base_url(), token=response["AuthenticationResult"].get("IdToken", "")
    )


def sign_in_as_evals_adjuster() -> HttpClient:
    """An ordinary Adjuster."""
    return sign_in("evals-adjuster", stored_in="evals/adjuster-password")
