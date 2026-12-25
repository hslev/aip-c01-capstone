"""Checking a Cognito ID token, which API Gateway does only for a REST API."""

import time
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import urllib3
from joserfc import jwt
from joserfc.errors import InvalidKeyIdError, JoseError
from joserfc.jwk import KeySet

from claims_handling.application import ADJUSTER_ROLE, AdjusterId

if TYPE_CHECKING:
    from collections.abc import Callable, Collection

# Cognito's and Lambda's clocks may differ a little.
_LEEWAY_S = 30
# Anyone can name a key that doesn't exist, and each new name asks Cognito.
_REFETCH_AFTER_S = 60


class TokenRefusedError(Exception):
    """The token opens nothing. The message says why, never what was in it."""


class IdTokens:
    """The ID tokens that one user pool gives its Adjusters."""

    def __init__(
        self,
        *,
        issuer: str,
        audiences: Collection[str],
        fetch_keys: Callable[[], Any],
        now: Callable[[], float] = time.time,
    ) -> None:
        """Keep ``fetch_keys``: a warm function asks for the pool's keys once."""
        self._fetch_keys = fetch_keys
        self._now = now
        self._keys: KeySet | None = None
        self._fetched_at = 0.0
        self._claims = jwt.JWTClaimsRegistry(
            now=lambda: int(now()),
            leeway=_LEEWAY_S,
            iss={"essential": True, "value": issuer},
            aud={"essential": True, "values": list(audiences)},
            # An access token has the same signature, but it isn't a sign-in.
            token_use={"essential": True, "value": "id"},
            exp={"essential": True},
            sub={"essential": True},
        )

    def adjuster_in(self, token: str) -> AdjusterId:
        """Whose token it is.

        Raises:
            TokenRefusedError: it is no valid ID token of an Adjuster.
        """
        try:
            claims = self._verified(token)
            self._claims.validate(claims)
        except (JoseError, ValueError) as error:
            # From None: the library's message may quote the token.
            raise TokenRefusedError(type(error).__name__) from None
        groups = claims.get("cognito:groups")
        # In text, "adjuster" would also be found inside another group's name.
        if not isinstance(groups, list) or ADJUSTER_ROLE not in groups:
            msg = "not an Adjuster"
            raise TokenRefusedError(msg)
        return AdjusterId(claims["sub"])

    def _verified(self, token: str) -> dict[str, Any]:
        if self._keys is None:
            self._keys = self._fetched()
        try:
            return self._decoded(token, self._keys)
        except InvalidKeyIdError:
            # Cognito may have changed its keys since.
            if self._now() - self._fetched_at < _REFETCH_AFTER_S:
                raise
            self._keys = self._fetched()
            return self._decoded(token, self._keys)

    def _fetched(self) -> KeySet:
        keys = KeySet.import_key_set(self._fetch_keys())
        self._fetched_at = self._now()
        return keys

    @staticmethod
    def _decoded(token: str, keys: KeySet) -> dict[str, Any]:
        # The one algorithm Cognito signs with; the token doesn't get to choose.
        return jwt.decode(token, keys, algorithms=["RS256"]).claims


class KeysUnavailableError(Exception):
    """The user pool didn't hand out its keys."""


def fetch_keys(issuer: str) -> object:
    """The public keys that a user pool publishes under its own address.

    Raises:
        KeysUnavailableError: it answered something else.
    """
    answer = urllib3.request(
        "GET",
        f"{issuer}/.well-known/jwks.json",
        timeout=urllib3.Timeout(connect=1, read=2),
        retries=urllib3.Retry(total=1, status_forcelist=(500, 502, 503)),
        redirect=False,
    )
    if answer.status != HTTPStatus.OK:
        raise KeysUnavailableError
    return answer.json()
