"""The password of the user that Bedrock and the Policy search log in as.

Made here and kept only in Secrets Manager, so git, the infrastructure's state and the
deploy role never have it.
"""

import asyncio
import json
import re
import secrets
from typing import TYPE_CHECKING

from botocore.config import Config
from botocore.exceptions import ClientError

from claims_handling.adapters.aws_errors import code_of

if TYPE_CHECKING:
    from boto3.session import Session
    from types_boto3_secretsmanager import SecretsManagerClient

    from capstone_platform.data_api import SqlExecutor

_USER = "policy_kb_user"
_GENERATED = re.compile(r"[0-9a-f]{64}")


class UnknownPasswordError(ValueError):
    """The secret holds something that wasn't generated here; its value is unsaid."""


def connect_to_secrets(session: Session) -> SecretsManagerClient:
    """Build the migrator's client for the one secret it may write."""
    return session.client(
        "secretsmanager",
        config=Config(
            connect_timeout=2,
            read_timeout=10,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


async def set_policy_index_password(
    database: SqlExecutor, client: SecretsManagerClient, *, secret_arn: str
) -> None:
    """Give the user the secret's password, making one if the secret is empty.

    The secret is written first and the password set every time, so that running it
    again repairs a run that stopped in between.

    Raises:
        UnknownPasswordError: someone else wrote the secret.
    """
    password = await asyncio.to_thread(_stored_or_new, client, secret_arn)
    await database.execute(f"ALTER ROLE {_USER} PASSWORD '{password}'")


def _stored_or_new(client: SecretsManagerClient, secret_arn: str) -> str:
    try:
        stored = client.get_secret_value(SecretId=secret_arn)
    except ClientError as error:
        # The same code for "no value yet" and for "no such secret"; writing to the
        # second one fails.
        if code_of(error) != "ResourceNotFoundException":
            raise
    else:
        password = json.loads(stored["SecretString"])["password"]
        # ALTER ROLE takes no parameters, so the value must be safe to print in SQL.
        if not isinstance(password, str) or not _GENERATED.fullmatch(password):
            raise UnknownPasswordError
        return password
    password = secrets.token_hex(32)
    client.put_secret_value(
        SecretId=secret_arn,
        SecretString=json.dumps({"username": _USER, "password": password}),
    )
    return password
