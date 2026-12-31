"""Who may see which Claims, on the deployed site's own origin (#109).

Run it with `mise run //backend/claims-handling/api:test:cloud`. Besides what
`test_open_claim_cloud.py` needs, it signs in as the users of
`mise run //infra:users:cloud-test-users`. Each run leaves two Claims, one assigned
to each Adjuster, and reads no document.
"""

import json
import uuid
from http import HTTPMethod, HTTPStatus
from pathlib import Path
from urllib.parse import urlencode

import pytest

from .deployed_site import sign_in, sign_in_as_evals_adjuster
from .http_journey import DETAILS, HttpClient

pytestmark = pytest.mark.cloud

_REPO = Path(__file__).resolve().parents[5]
_OPENAPI = _REPO / "backend/shared/contracts/openapi/api.json"
_ROUTES = [
    (HTTPMethod(method.upper()), path)
    for path, operations in json.loads(_OPENAPI.read_bytes())["paths"].items()
    for method in operations
]


@pytest.fixture
def adjusters() -> tuple[HttpClient, HttpClient]:
    """Two Adjusters, signed in."""
    second = sign_in(
        "test-second-adjuster",
        stored_in="evals/second-adjuster-password",
    )
    return sign_in_as_evals_adjuster(), second


@pytest.fixture
def analyst() -> HttpClient:
    """An Analyst, signed in: a real user of the site, but not of Claims."""
    return sign_in("test-analyst", stored_in="evals/analyst-password")


def _open_claim(client: HttpClient) -> str:
    opened = client.open_claim(key=str(uuid.uuid4()))
    assert opened.status == HTTPStatus.CREATED, opened.json
    return str(opened.json["claim_id"])


def _my_claims(client: HttpClient) -> set[str]:
    """Every page of the list, so a stranger's Claim can't hide behind a cursor."""
    claim_ids: set[str] = set()
    query = {"limit": "50"}
    while True:
        page = client.send(HTTPMethod.GET, f"/claims?{urlencode(query)}")
        assert page.status == HTTPStatus.OK, page.json
        claim_ids |= {claim["claim_id"] for claim in page.json["claims"]}
        if page.json["next_cursor"] is None:
            return claim_ids
        query["cursor"] = page.json["next_cursor"]


def test_no_adjuster_finds_anothers_claim(
    adjusters: tuple[HttpClient, HttpClient],
) -> None:
    """A different answer for a Claim that exists would tell a stranger it does."""
    first, second = adjusters
    of_first, of_second = _open_claim(first), _open_claim(second)

    listed_to_first, listed_to_second = _my_claims(first), _my_claims(second)

    assert of_first in listed_to_first
    assert of_second in listed_to_second
    assert listed_to_first.isdisjoint(listed_to_second)
    for client, anothers in ((first, of_second), (second, of_first)):
        foreign = client.send(HTTPMethod.GET, f"/claims/{anothers}")
        unknown = client.send(HTTPMethod.GET, f"/claims/{uuid.uuid7()}")
        assert foreign.status == HTTPStatus.NOT_FOUND
        assert foreign == unknown


@pytest.mark.parametrize(("method", "path"), _ROUTES)
def test_an_analyst_is_refused_on_every_route(
    analyst: HttpClient, method: HTTPMethod, path: str
) -> None:
    """The routes come from the published contract, so a new one is tested at once."""
    # API Gateway refuses a write without a body before our code sees the caller.
    is_write = method is not HTTPMethod.GET

    answer = analyst.send(
        method,
        path.format(claim_id=uuid.uuid7()),
        body=DETAILS if is_write else None,
        key=str(uuid.uuid4()) if is_write else None,
    )

    assert answer.status == HTTPStatus.FORBIDDEN, answer.json
    assert answer.content_type == "application/problem+json"
    assert answer.json["type"] == "Forbidden"
