"""ID tokens like Cognito's, signed with keys of our own."""

import time
from typing import Any

from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey

ISSUER = "https://cognito-idp.eu-central-1.amazonaws.com/eu-central-1_Example"
WEB_CLIENT = "web-client"
# Made once, while the tests are collected: a key takes a good part of a second.
POOL_KEY = RSAKey.generate_key(2048, parameters={"kid": "pool-1"})
NEXT_POOL_KEY = RSAKey.generate_key(2048, parameters={"kid": "pool-2"})
SOMEONE_ELSES_KEY = RSAKey.generate_key(2048, parameters={"kid": "pool-1"})


def published(*keys: RSAKey) -> dict[str, Any]:
    """The key document at the user pool's address."""
    return dict(KeySet(list(keys)).as_dict(private=False))


def id_token(key: RSAKey = POOL_KEY, **claims: object) -> str:
    """A signed-in Adjuster's token, with any claim replaced, or left out by None."""
    now = int(time.time())
    known: dict[str, object] = {
        "iss": ISSUER,
        "aud": WEB_CLIENT,
        "sub": "dana-sub",
        "token_use": "id",
        "cognito:groups": ["adjuster"],
        "iat": now,
        "exp": now + 3600,
        "name": "Dana Reyes",
    }
    kept = {name: value for name, value in (known | claims).items() if value}
    return jwt.encode({"alg": "RS256", "kid": key.kid}, kept, key)
