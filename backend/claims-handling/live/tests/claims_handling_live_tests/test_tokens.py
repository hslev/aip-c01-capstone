"""Which tokens open the WebSocket."""

import time
from typing import TYPE_CHECKING

import boto3
import pytest
from joserfc import jwt
from joserfc.jwk import OctKey

from claims_handling_live.tokens import (
    IdTokens,
    KeysUnavailableError,
    TokenRefusedError,
    fetch_keys,
)

from .id_tokens import (
    ISSUER,
    NEXT_POOL_KEY,
    POOL_KEY,
    SOMEONE_ELSES_KEY,
    WEB_CLIENT,
    id_token,
    published,
)

if TYPE_CHECKING:
    from joserfc.jwk import RSAKey


class Pool:
    """A user pool's key document, and how often it was asked for."""

    def __init__(self, *keys: RSAKey) -> None:
        """Publish ``keys``."""
        self.keys = keys
        self.asked = 0

    def __call__(self) -> object:
        """The document as it is now."""
        self.asked += 1
        return published(*self.keys)


class Watch:
    """The time, which a test moves on."""

    def __init__(self) -> None:
        """Start now, because the tokens do."""
        self.moment = time.time()

    def __call__(self) -> float:
        """The moment it stands at."""
        return self.moment


def _tokens(pool: Pool, watch: Watch | None = None) -> IdTokens:
    return IdTokens(
        issuer=ISSUER,
        audiences=[WEB_CLIENT, "machine-client"],
        fetch_keys=pool,
        now=watch or Watch(),
    )


def test_an_adjusters_id_token_names_them() -> None:
    """By the id their Claims are stored under."""
    assert _tokens(Pool(POOL_KEY)).adjuster_in(id_token()) == "dana-sub"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("not-a-token", id="no token at all"),
        pytest.param("", id="nothing"),
        pytest.param(id_token(SOMEONE_ELSES_KEY), id="signed by someone else"),
        pytest.param(id_token(iss=f"{ISSUER}2"), id="of another user pool"),
        pytest.param(id_token(aud="other-client"), id="of another app"),
        pytest.param(id_token(token_use="access"), id="an access token"),  # noqa: S106 -- a claim, not a password (expires 2027-12-31)
        pytest.param(id_token(token_use=None), id="of no known use"),
        pytest.param(id_token(exp=int(time.time()) - 60), id="expired"),
        pytest.param(id_token(exp=None), id="never expires"),
        pytest.param(id_token(sub=None), id="of nobody"),
        pytest.param(id_token(**{"cognito:groups": None}), id="in no group"),
        pytest.param(id_token(**{"cognito:groups": ["analyst"]}), id="an Analyst's"),
        pytest.param(id_token(**{"cognito:groups": "ex-adjuster"}), id="not a list"),
        pytest.param(
            f"{id_token().rsplit('.', 1)[0]}.", id="with its signature cut off"
        ),
        pytest.param(
            jwt.encode(
                {"alg": "HS256", "kid": "pool-1"},
                {"iss": ISSUER},
                OctKey.import_key("public knowledge, long enough to sign with"),
                algorithms=["HS256"],
            ),
            id="signed with a shared secret",
        ),
    ],
)
def test_any_other_token_is_refused_without_quoting_it(token: str) -> None:
    """What refuses it is logged by name."""
    with pytest.raises(TokenRefusedError) as caught:
        _tokens(Pool(POOL_KEY)).adjuster_in(token)

    assert not token or token not in str(caught.value)
    assert caught.value.__cause__ is None


def test_the_keys_are_asked_for_once_until_the_pool_changes_them() -> None:
    """Cognito publishes a new key before it signs with it."""
    pool, watch = Pool(POOL_KEY), Watch()
    tokens = _tokens(pool, watch)
    tokens.adjuster_in(id_token())
    tokens.adjuster_in(id_token())
    assert pool.asked == 1

    pool.keys = (POOL_KEY, NEXT_POOL_KEY)
    watch.moment += 61

    assert tokens.adjuster_in(id_token(NEXT_POOL_KEY)) == "dana-sub"


def test_made_up_keys_do_not_make_us_ask_again_and_again() -> None:
    """Anyone can send them, before any check has passed."""
    pool = Pool(POOL_KEY)
    tokens = _tokens(pool)

    for _ in range(3):
        with pytest.raises(TokenRefusedError):
            tokens.adjuster_in(id_token(NEXT_POOL_KEY))

    assert pool.asked == 1


def test_the_keys_come_from_the_pools_own_address(moto: str) -> None:
    """Under the address that Cognito documents; moto serves it too."""
    pool = boto3.session.Session().client("cognito-idp").create_user_pool(PoolName="s")
    pool_id = pool["UserPool"].get("Id", "")

    keys = fetch_keys(f"{moto}/{pool_id}")

    assert isinstance(keys, dict)
    assert {key["kty"] for key in keys["keys"]} == {"RSA"}
    with pytest.raises(KeysUnavailableError):
        fetch_keys(f"{moto}/moto-api/nothing")
