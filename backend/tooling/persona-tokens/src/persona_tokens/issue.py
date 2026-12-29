"""Signing in as a Persona's test user on a developer's behalf."""

import base64
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Protocol

from persona_tokens.errors import (
    MalformedRequestError,
    NotADeveloperError,
    OtherClientError,
    UnknownPersonaError,
)

if TYPE_CHECKING:
    from collections.abc import Collection

# The Cognito group in infra/stacks/dev-tools.
DEVELOPER_GROUP = "developer"


@dataclass(frozen=True, slots=True, kw_only=True)
class Caller:
    """What the caller's verified ID token says about them."""

    sub: str
    groups: frozenset[str]
    client_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PersonaToken:
    """What a developer gets; Cognito's other tokens never come this far."""

    id_token: str
    expires_at: datetime


class Passwords(Protocol):
    """Where ``users:personas`` keeps the passwords of the Personas' users."""

    def password_of(self, persona_id: str) -> str:
        """The password as it is now."""
        ...


class Staff(Protocol):
    """The user pool, as far as signing in goes."""

    def id_token_of(self, username: str, *, password: str) -> str:
        """Sign the user in and return the ID token alone."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class IssuePersonaToken:
    """Give a Persona's token to a developer who asks for it."""

    web_client_id: str
    persona_ids: Collection[str]
    passwords: Passwords
    staff: Staff

    def __call__(self, persona_id: str | None, *, caller: Caller) -> PersonaToken:
        """Sign in as the Persona's user, for a developer signed in on the site.

        ``persona_id`` is None if the request couldn't be understood. The caller is
        judged first, so nobody else learns what a request has to look like.

        Raises:
            NotADeveloperError: the caller isn't in the group.
            OtherClientError: their token is from another app client. The Personas'
                own tokens are, and so are the tokens of evals and cloud tests.
            MalformedRequestError: there is no id.
            UnknownPersonaError: the id isn't one of the Personas'.
        """
        if DEVELOPER_GROUP not in caller.groups:
            raise NotADeveloperError
        if caller.client_id != self.web_client_id:
            raise OtherClientError
        if persona_id is None:
            raise MalformedRequestError
        if persona_id not in self.persona_ids:
            raise UnknownPersonaError
        # On every request, although `secrets-at-cold-start` has secrets fetched once:
        # `users:personas` replaces the passwords, and a warm function that kept the
        # old one would fail until AWS happens to retire it.
        password = self.passwords.password_of(persona_id)
        token = self.staff.id_token_of(f"persona-{persona_id}", password=password)
        return PersonaToken(id_token=token, expires_at=_expiry_of(token))


def _expiry_of(token: str) -> datetime:
    # From the token itself: Cognito's `ExpiresIn` is about the access token. The
    # signature needs no check, because the token came from Cognito a moment ago.
    payload = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    return datetime.fromtimestamp(claims["exp"], UTC)
