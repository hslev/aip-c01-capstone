"""Signing in as a Persona's test user on a developer's behalf."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from persona_tokens.domain import Caller, InvalidInput, NotFound, require_developer

if TYPE_CHECKING:
    from collections.abc import Collection

    from persona_tokens.application.ports import Passwords, PersonaToken, Staff


@dataclass(kw_only=True)
class MalformedRequestError(InvalidInput):
    """The body isn't JSON with one Persona id in it."""

    @override
    def __str__(self) -> str:
        return "the request holds no Persona id"


@dataclass(kw_only=True)
class UnknownPersonaError(NotFound):
    """There is no such Persona. The id stays out: it could be any text."""

    @override
    def __str__(self) -> str:
        return "no such Persona"


@dataclass(frozen=True, slots=True, kw_only=True)
class IssuePersonaTokenCommand:
    """Who wants to become whom.

    ``persona_id`` is None if the request couldn't be understood. The caller is
    judged first, so nobody else learns what a request has to look like.
    """

    persona_id: str | None
    caller: Caller


@dataclass(frozen=True, slots=True, kw_only=True)
class IssuePersonaToken:
    """Give a Persona's token to a developer who asks for it."""

    web_client_id: str
    developer_group: str
    persona_ids: Collection[str]
    # What `users:personas` puts before the id.
    username_prefix: str
    passwords: Passwords
    staff: Staff

    async def __call__(self, cmd: IssuePersonaTokenCommand) -> PersonaToken:
        """Sign in as the Persona's user, for a developer signed in on the site.

        Raises:
            NotADeveloperError: the caller isn't in the group.
            OtherClientError: their token is from another app client.
            MalformedRequestError: there is no id.
            UnknownPersonaError: the id isn't one of the Personas'.
            NotSetUpError: the Persona's user can't sign in until it is repaired.
            BusyError: the passwords or the pool can't be reached right now.
        """
        require_developer(
            cmd.caller, group=self.developer_group, web_client_id=self.web_client_id
        )
        if cmd.persona_id is None:
            raise MalformedRequestError
        if cmd.persona_id not in self.persona_ids:
            raise UnknownPersonaError
        # On every request, the exception that `secrets-at-cold-start` names:
        # `users:personas` replaces the passwords, and a warm function that kept the
        # old one would fail until AWS happens to retire it.
        password = await self.passwords.password_of(cmd.persona_id)
        return await self.staff.token_of(
            f"{self.username_prefix}{cmd.persona_id}", password=password
        )
