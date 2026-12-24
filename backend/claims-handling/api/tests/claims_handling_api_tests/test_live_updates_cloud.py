"""A Claim's changes reach an open page over the deployed site's WebSocket (#119).

Run it with `mise run //backend/claims-handling/api:test:cloud`; it needs what
test_open_claim_cloud.py needs. Only this test has the real CloudFront, authorizer,
roles and connection endpoint in the way. Each run leaves one Claim, assigned to the
evals user, and costs no extraction.
"""

import json
import time

import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect
from websockets.typing import Subprotocol

from contracts.claims_handling.live import SUBPROTOCOL

from .deployed_site import live_url, sign_in_as_evals_adjuster
from .http_journey import open_by_upload

pytestmark = pytest.mark.cloud

# The API has woken Aurora by then, but every function of the pipeline may be cold.
_NEWS_S = 120


def _protocols(token: str) -> list[Subprotocol]:
    return [Subprotocol(SUBPROTOCOL), Subprotocol(token)]


def test_an_open_page_hears_that_its_claim_changed() -> None:
    """From the upload to the message, without asking the API once."""
    client = sign_in_as_evals_adjuster()
    # A plain bool, so that a failure doesn't print the token.
    is_signed_in = bool(client.token)
    assert is_signed_in

    with connect(live_url(), subprotocols=_protocols(client.token or "")) as page:
        assert page.subprotocol == SUBPROTOCOL
        claim_id = open_by_upload(client, b"not a pdf")

        heard: list[str] = []
        deadline = time.monotonic() + _NEWS_S
        while "awaiting_review" not in heard:
            message = json.loads(page.recv(timeout=deadline - time.monotonic()))
            # The evals user's other Claims may change at the same time.
            if message["claim_id"] == claim_id:
                assert message.keys() == {"type", "claim_id", "state"}
                heard.append(message["state"])


@pytest.mark.parametrize("protocols", [None, _protocols("no-token")])
def test_nobody_listens_without_a_token(protocols: list[Subprotocol] | None) -> None:
    """The site's origin is public, and so is this path."""
    with pytest.raises(InvalidStatus) as refused:
        connect(live_url(), subprotocols=protocols)

    assert refused.value.response.status_code in {401, 403}
