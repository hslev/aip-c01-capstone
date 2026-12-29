"""Stand-ins for SSM and Cognito, and the requests API Gateway would pass on."""

import base64
import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from persona_tokens.application import BusyError, NotSetUpError, PersonaToken

if TYPE_CHECKING:
    from collections.abc import Mapping

WEB_CLIENT = "web-client-id"
MACHINE_CLIENT = "machine-client-id"
PERSONA_IDS = ("adjuster-fl", "adjuster-tx", "supervisor-fl", "analyst", "admin")
DEVELOPER = {
    "sub": "developer-sub",
    "aud": WEB_CLIENT,
    "cognito:groups": "developer",
    "name": "Dana Developer",
}


def id_token(claims: Mapping[str, object]) -> str:
    """A token shaped like Cognito's; nobody here checks its signature."""
    parts = [{"alg": "RS256", "kid": "k1"}, claims]
    encoded = [
        base64.urlsafe_b64encode(json.dumps(part).encode()).rstrip(b"=").decode()
        for part in parts
    ]
    return ".".join([*encoded, "c2lnbmF0dXJl"])


class InMemoryPasswords:
    """The parameters `users:personas` writes."""

    def __init__(self) -> None:
        """One password per Persona."""
        self.stored = {
            persona_id: f"planted-password-{persona_id}" for persona_id in PERSONA_IDS
        }
        self.is_down = False
        # What no port promises: a bug, or an answer nobody expected.
        self.failure: Exception | None = None

    async def password_of(self, persona_id: str) -> str:
        """The password as it is now."""
        if self.failure is not None:
            raise self.failure
        if self.is_down:
            raise BusyError(dependency="ssm")
        if persona_id not in self.stored:
            raise NotSetUpError(dependency="ssm")
        return self.stored[persona_id]


class InMemoryStaff:
    """The Personas' users in the pool, with the passwords they have there."""

    def __init__(self) -> None:
        """Every Persona's user, its password in line with the parameter."""
        self.passwords = {
            f"persona-{persona_id}": f"planted-password-{persona_id}"
            for persona_id in PERSONA_IDS
        }
        self.expires_at = datetime(2026, 12, 29, 13, tzinfo=UTC)
        self.with_temporary_password: set[str] = set()
        self.is_down = False
        # What no port promises: a bug, or an answer nobody expected.
        self.failure: Exception | None = None

    async def token_of(self, username: str, *, password: str) -> PersonaToken:
        """Sign the user in."""
        if self.failure is not None:
            raise self.failure
        if self.is_down:
            raise BusyError(dependency="cognito")
        if (
            self.passwords.get(username) != password
            or username in self.with_temporary_password
        ):
            raise NotSetUpError(dependency="cognito")
        return PersonaToken(
            id_token=id_token(
                {
                    "cognito:username": username,
                    "exp": int(self.expires_at.timestamp()),
                }
            ),
            expires_at=self.expires_at,
        )


def asking_for(
    persona_id: str = "admin",
    *,
    claims: Mapping[str, object] = DEVELOPER,
    raw: str | None = None,
) -> dict[str, Any]:
    """A proxy event of a REST API whose Cognito authorizer let the token through.

    ``raw`` replaces the well-formed body.
    """
    return {
        "httpMethod": "POST",
        "resource": "/persona-token",
        "path": "/persona-token",
        "headers": {"Authorization": id_token(claims)},
        "requestContext": {
            "requestId": "request-1",
            "authorizer": {"claims": claims},
        },
        "body": json.dumps({"persona_id": persona_id}) if raw is None else raw,
        "isBase64Encoded": False,
    }
