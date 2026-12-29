"""Who may become a Persona: a developer who signed in on the site."""

from dataclasses import dataclass
from typing import override

from persona_tokens.domain.errors import Forbidden

# The Cognito group in infra/stacks/dev-tools.
DEVELOPER_GROUP = "developer"


@dataclass(frozen=True, slots=True, kw_only=True)
class Caller:
    """What the caller's verified ID token says about them."""

    sub: str
    groups: frozenset[str]
    client_id: str


@dataclass(kw_only=True)
class NotADeveloperError(Forbidden):
    """The caller isn't in the developers' group."""

    sub: str

    @override
    def __str__(self) -> str:
        return f"{self.sub} isn't a developer"


@dataclass(kw_only=True)
class OtherClientError(Forbidden):
    """The caller didn't sign in on the site."""

    sub: str

    @override
    def __str__(self) -> str:
        return f"{self.sub} didn't sign in on the site"


def require_developer(caller: Caller, *, web_client_id: str) -> None:
    """Let only a developer pass who signed in on the site.

    Raises:
        NotADeveloperError: the caller isn't in the group.
        OtherClientError: their token is from another app client. The Personas'
            own tokens are, and so are the tokens of evals and cloud tests.
    """
    if DEVELOPER_GROUP not in caller.groups:
        raise NotADeveloperError(sub=caller.sub)
    if caller.client_id != web_client_id:
        raise OtherClientError(sub=caller.sub)
