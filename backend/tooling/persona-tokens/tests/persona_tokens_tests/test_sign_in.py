"""Signing a Persona's user in as the deployed function does, and AWS being busy.

Behaviour shared with the fakes lives in ``test_ports_contract.py``.
"""

import base64
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import boto3
import pytest
from botocore.stub import Stubber

from persona_tokens.adapters import CognitoStaff, SsmPasswords
from persona_tokens.application import (
    BusyError,
    Caller,
    IssuePersonaTokenCommand,
)
from persona_tokens.entrypoints import Settings, compose

if TYPE_CHECKING:
    from types_boto3_cognito_idp import CognitoIdentityProviderClient
    from types_boto3_ssm import SSMClient

PARAMETER = "/aip-c01-capstone/dev/personas/analyst/password"
# With every kind of character the pool asks for.
PASSWORD = f"{secrets.token_urlsafe()}aA1-"
DEVELOPER = Caller(
    sub="developer-sub", groups=frozenset({"developer"}), client_id="web-client-id"
)


def _become(persona_id: str) -> IssuePersonaTokenCommand:
    return IssuePersonaTokenCommand(persona_id=persona_id, caller=DEVELOPER)


@pytest.fixture
def cognito(moto: str) -> CognitoIdentityProviderClient:
    """Moto's Cognito."""
    assert moto
    return boto3.session.Session().client("cognito-idp")


@pytest.fixture
def ssm(moto: str) -> SSMClient:
    """Moto's SSM."""
    assert moto
    return boto3.session.Session().client("ssm")


@pytest.fixture
def pool_id(
    cognito: CognitoIdentityProviderClient,
    ssm: SSMClient,
    monkeypatch: pytest.MonkeyPatch,
) -> str:
    """A pool with the Analyst's user, and the function's settings for it."""
    pool_id = cognito.create_user_pool(PoolName="staff")["UserPool"]["Id"]
    client = cognito.create_user_pool_client(
        UserPoolId=pool_id,
        ClientName="machine",
        ExplicitAuthFlows=["ALLOW_ADMIN_USER_PASSWORD_AUTH"],
    )["UserPoolClient"]
    cognito.admin_create_user(
        UserPoolId=pool_id, Username="persona-analyst", MessageAction="SUPPRESS"
    )
    _set_password(cognito, ssm, pool_id, PASSWORD)
    for name, value in {
        "USER_POOL_ID": pool_id,
        "WEB_CLIENT_ID": "web-client-id",
        "MACHINE_CLIENT_ID": client.get("ClientId", ""),
        # As the stack's jsonencode writes them.
        "PERSONA_IDS": '["analyst","admin"]',
        "USERNAME_PREFIX": "persona-",
        "DEVELOPER_GROUP": "developer",
        "PASSWORD_PREFIX": "/aip-c01-capstone/dev/personas",
    }.items():
        monkeypatch.setenv(f"PERSONA_TOKENS_{name}", value)
    return pool_id


def _set_password(
    cognito: CognitoIdentityProviderClient, ssm: SSMClient, pool_id: str, password: str
) -> None:
    """What `users:personas` does on every run."""
    cognito.admin_set_user_password(
        UserPoolId=pool_id,
        Username="persona-analyst",
        Password=password,
        Permanent=True,
    )
    ssm.put_parameter(
        Name=PARAMETER, Value=password, Type="SecureString", Overwrite=True
    )


@pytest.mark.usefixtures("pool_id")
async def test_the_token_is_the_personas_id_token_with_its_own_expiry() -> None:
    """Cognito answers with three tokens, and only this one names the Persona."""
    issued = await compose(Settings())(_become("analyst"))

    payload = issued.id_token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    assert {**claims, "token_use": "id"} == claims
    assert claims["cognito:username"] == "persona-analyst"
    assert issued.expires_at.timestamp() == claims["exp"]
    assert issued.expires_at - datetime.now(UTC) > timedelta(minutes=5)


async def test_a_new_password_works_at_once(
    cognito: CognitoIdentityProviderClient, ssm: SSMClient, pool_id: str
) -> None:
    """Rerunning `users:personas` must not break the functions already running."""
    issue = compose(Settings())
    await issue(_become("analyst"))

    _set_password(cognito, ssm, pool_id, f"{PASSWORD}2")

    assert (await issue(_become("analyst"))).id_token


# Stubbed, because no fake can show this: which codes mean "busy" is the adapter's own
# knowledge, and moto neither throttles nor answers 5xx on request. The codes are those
# in the two services' API references.
@pytest.mark.timeout(30)  # the first client of a run loads botocore's service model
@pytest.mark.parametrize(
    ("code", "status"),
    [("ThrottlingException", 400), ("InternalServerError", 500)],
)
async def test_a_busy_ssm_is_worth_another_try(code: str, status: int) -> None:
    """Only these: a missing right, for one, stays the bug it is."""
    client = boto3.session.Session().client("ssm")
    with Stubber(client) as stubber:
        stubber.add_client_error("get_parameter", code, http_status_code=status)

        with pytest.raises(BusyError):
            await SsmPasswords(client=client, prefix="/personas").password_of("analyst")


@pytest.mark.timeout(30)  # as above
@pytest.mark.parametrize(
    ("code", "status"),
    [("TooManyRequestsException", 400), ("InternalErrorException", 500)],
)
async def test_a_busy_cognito_is_worth_another_try(code: str, status: int) -> None:
    """Or the site would tell the developer to repair a user who is fine."""
    client = boto3.session.Session().client("cognito-idp")
    with Stubber(client) as stubber:
        stubber.add_client_error("admin_initiate_auth", code, http_status_code=status)

        with pytest.raises(BusyError):
            await CognitoStaff(
                client=client, user_pool_id="us-east-1_pool", client_id="client"
            ).token_of("persona-analyst", password=PASSWORD)
