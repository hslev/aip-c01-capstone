"""A user pool like the foundation stack's, on moto."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3

if TYPE_CHECKING:
    from collections.abc import Mapping

    from types_boto3_cognito_idp import CognitoIdentityProviderClient
    from types_boto3_ssm import SSMClient

CONTRACT = "/aip-c01-capstone/dev/foundation"


@dataclass(frozen=True, slots=True, kw_only=True)
class Pool:
    """The pool, its machine client, and the client to look at it with."""

    cognito: CognitoIdentityProviderClient
    ssm: SSMClient
    pool_id: str
    client_id: str

    def roles_of(self, username: str) -> list[str]:
        """The user's groups."""
        response = self.cognito.admin_list_groups_for_user(
            Username=username, UserPoolId=self.pool_id
        )
        return [group["GroupName"] for group in response["Groups"]]

    def publish_as(self, environment: str) -> None:
        """Make this the user pool of another environment too."""
        self.ssm.put_parameter(
            Name=f"/aip-c01-capstone/{environment}/foundation/user-pool-id",
            Value=self.pool_id,
            Type="String",
        )

    def attributes_of(self, username: str) -> Mapping[str, str]:
        """The user's attributes, without Cognito's own `sub`."""
        user = self.cognito.admin_get_user(Username=username, UserPoolId=self.pool_id)
        return {
            attribute["Name"]: attribute["Value"]
            for attribute in user["UserAttributes"]
            if attribute["Name"] != "sub"
        }


def deploy_pool() -> Pool:
    """Create what the foundation stack creates, as far as these tasks see it.

    And the `developer` group, which the dev-tools stack adds to the pool.
    """
    session = boto3.session.Session()
    cognito = session.client("cognito-idp")
    ssm = session.client("ssm")
    pool_id = cognito.create_user_pool(
        PoolName="staff",
        AliasAttributes=["email"],
        AdminCreateUserConfig={"AllowAdminCreateUserOnly": True},
        Policies={
            "PasswordPolicy": {
                "MinimumLength": 14,
                "RequireLowercase": True,
                "RequireUppercase": True,
                "RequireNumbers": True,
                "RequireSymbols": True,
            }
        },
        Schema=[{"Name": "region", "AttributeDataType": "String", "Mutable": True}],
    )["UserPool"]["Id"]
    for role in ("adjuster", "claims-supervisor", "analyst", "admin", "developer"):
        cognito.create_group(GroupName=role, UserPoolId=pool_id)
    client_id = cognito.create_user_pool_client(
        UserPoolId=pool_id,
        ClientName="machine",
        ExplicitAuthFlows=["ALLOW_ADMIN_USER_PASSWORD_AUTH"],
    )["UserPoolClient"]["ClientId"]
    for key, value in {"user-pool-id": pool_id, "machine-client-id": client_id}.items():
        ssm.put_parameter(Name=f"{CONTRACT}/{key}", Value=value, Type="String")
    return Pool(cognito=cognito, ssm=ssm, pool_id=pool_id, client_id=client_id)
