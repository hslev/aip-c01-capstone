"""Finding a staff user's id in the Cognito user pool."""

import boto3
import pytest
from botocore.exceptions import EndpointConnectionError

from claims_handling.adapters.cognito import CognitoStaffUsers
from claims_handling.application import Unavailable, UpstreamFailed

from .refusals import refusal


@pytest.mark.usefixtures("moto")
async def test_a_username_leads_to_the_sub_its_claims_are_stored_under() -> None:
    """Tokens carry the sub, so that is the id on a Claim."""
    cognito = boto3.session.Session().client("cognito-idp", region_name="us-east-1")
    pool = cognito.create_user_pool(PoolName="staff")["UserPool"].get("Id", "")
    created = cognito.admin_create_user(UserPoolId=pool, Username="evals-adjuster")
    sub = next(
        attribute.get("Value")
        for attribute in created["User"].get("Attributes", [])
        if attribute["Name"] == "sub"
    )
    # A person may call themselves anything.
    cognito.admin_create_user(
        UserPoolId=pool,
        Username="dana.reyes",
        UserAttributes=[{"Name": "name", "Value": "ghost"}],
    )

    staff = CognitoStaffUsers(client=cognito, user_pool_id=pool)

    assert await staff.find("evals-adjuster") == sub
    assert await staff.find("ghost") is None


class _FailingCognito:
    def __init__(self, error: Exception) -> None:
        self._error = error

    def admin_get_user(self, **_: object) -> None:
        raise self._error


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (refusal("TooManyRequestsException"), Unavailable),
        (EndpointConnectionError(endpoint_url="cognito"), Unavailable),
        (refusal("ResourceNotFoundException"), UpstreamFailed),
    ],
)
async def test_a_failure_is_not_an_unknown_user(
    error: Exception, category: type[Exception]
) -> None:
    """A wrong pool must fail, or the sweep would quietly do nothing for ever."""
    staff = CognitoStaffUsers(
        client=_FailingCognito(error),  # ty: ignore[invalid-argument-type] -- only the call it makes (expires 2027-12-31)
        user_pool_id="pool",
    )

    with pytest.raises(category) as caught:
        await staff.find("evals-adjuster")
    assert "planted" not in str(caught.value)
