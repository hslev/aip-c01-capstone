"""Ports: the Personas' stored passwords and their users, and how both can fail."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, override

from persona_tokens.domain import Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class PersonaToken:
    """What a developer gets; Cognito's other tokens never come this far."""

    id_token: str = field(repr=False)
    expires_at: datetime


@dataclass(kw_only=True)
class BusyError(Unavailable):
    """The dependency throttled us, was down or couldn't be reached."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class NotSetUpError(UpstreamFailed):
    """The Persona's user can't sign in with the stored password, or has none."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} doesn't have the Persona's user as it should be"


class Passwords(Protocol):
    """Where ``users:personas`` keeps the passwords of the Personas' users."""

    async def password_of(self, persona_id: str) -> str:
        """The password as it is now.

        Raises:
            NotSetUpError: there is none.
            BusyError: the store can't answer right now.
        """
        ...


class Staff(Protocol):
    """The user pool, as far as signing in goes."""

    async def token_of(self, username: str, *, password: str) -> PersonaToken:
        """Sign the user in; only the ID token comes back.

        Raises:
            NotSetUpError: there is no such user, or the password isn't theirs for good.
            BusyError: the pool can't answer right now.
        """
        ...
