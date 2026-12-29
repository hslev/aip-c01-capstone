"""The Personas' passwords in SSM."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from persona_tokens.adapters.aws_errors import translated
from persona_tokens.adapters.deadlines import DEADLINES

if TYPE_CHECKING:
    from boto3.session import Session
    from types_boto3_ssm import SSMClient


def connect_to_ssm(session: Session) -> SSMClient:
    """The client with this service's deadlines."""
    return session.client("ssm", config=DEADLINES)


@dataclass(frozen=True, slots=True, kw_only=True)
class SsmPasswords:
    """The parameters ``<prefix>/<persona id>/password``."""

    client: SSMClient
    prefix: str

    async def password_of(self, persona_id: str) -> str:
        """The password as it is now.

        Raises:
            NotSetUpError: there is none.
            BusyError: SSM can't answer right now.
        """
        with translated("ssm"):
            response = await asyncio.to_thread(
                self.client.get_parameter,
                Name=f"{self.prefix}/{persona_id}/password",
                WithDecryption=True,
            )
        return response["Parameter"].get("Value", "")
