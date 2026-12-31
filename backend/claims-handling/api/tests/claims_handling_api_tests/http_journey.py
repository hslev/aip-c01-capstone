"""The slice over real HTTP, the same against Floci and against the deployed site."""

import json
import time
import uuid
from dataclasses import dataclass, field
from http import HTTPMethod, HTTPStatus
from typing import TYPE_CHECKING, Any, get_args
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import urllib3

from contracts.claims_handling.api import FieldKey

if TYPE_CHECKING:
    from collections.abc import Mapping

DETAILS = {
    "opened_by": "form",
    "policy_number": "FL12345678",
    "date_of_loss": "2026-04-30",
    "region": "FL",
}
# Aurora takes about 15 s to wake, so a client keeps trying for longer.
_WAKING_S = 90


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    """An HTTP response, whatever its status."""

    status: int
    content_type: str
    json: dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpClient:
    """One signed-in user of the API at ``base_url``."""

    base_url: str
    # Pytest prints a failed test's arguments, and this is one of them.
    token: str | None = field(repr=False)

    def send(
        self,
        method: HTTPMethod,
        path: str,
        *,
        body: object = None,
        key: str | None = None,
    ) -> Answer:
        """Send one request."""
        headers = {"Content-Type": "application/json"}
        if self.token is not None:
            headers["Authorization"] = self.token
        if key is not None:
            headers["Idempotency-Key"] = key
        request = Request(  # noqa: S310 -- the API under test (expires 2027-12-31)
            f"{self.base_url}{path}",
            method=method,
            headers=headers,
            data=None if body is None else json.dumps(body).encode(),
        )
        try:
            response = urlopen(request, timeout=40)  # noqa: S310 -- as above (expires 2027-12-31)
        except HTTPError as error:
            response = error
        with response:
            return Answer(
                status=response.status or 0,
                content_type=response.headers["Content-Type"],
                json=json.loads(response.read()),
            )

    def open_claim(self, *, key: str, body: object = DETAILS) -> Answer:
        """Open a Claim, retrying with the same key while Aurora wakes."""
        deadline = time.monotonic() + _WAKING_S
        while True:
            answer = self.send(HTTPMethod.POST, "/claims", body=body, key=key)
            is_waking = answer.status == HTTPStatus.SERVICE_UNAVAILABLE
            if not is_waking or time.monotonic() > deadline:
                return answer
            time.sleep(3)


def open_a_claim_and_find_it(client: HttpClient) -> None:
    """Open one Claim with a retry, then see it once in My Claims.

    Not first: the `cloud` tests run in parallel as the same Adjuster.
    """
    key = str(uuid.uuid4())

    opened = client.open_claim(key=key)
    again = client.open_claim(key=key)
    page = client.send(HTTPMethod.GET, "/claims?limit=20")

    assert opened.status == HTTPStatus.CREATED, opened.json
    assert opened.json["state"] == "opened"
    assert again.json == opened.json
    assert page.status == HTTPStatus.OK
    listed = {name: value for name, value in opened.json.items() if name != "upload"}
    assert page.json["claims"].count(listed) == 1


def open_by_upload(client: HttpClient, content: bytes) -> str:
    """Open a Claim and upload ``content`` as its Proof of Loss; returns its id."""
    opened = client.open_claim(key=str(uuid.uuid4()), body={"opened_by": "upload"})
    assert opened.status == HTTPStatus.CREATED, opened.json
    send_document(opened.json["upload"], content)
    return str(opened.json["claim_id"])


def send_document(grant: dict[str, Any], content: bytes) -> None:
    """Send a document to the bucket with the permission the API gave for it."""
    form = {**grant["fields"], "file": ("claim.pdf", content, "application/pdf")}
    sent = urllib3.request("POST", grant["url"], fields=form)
    assert sent.status == HTTPStatus.NO_CONTENT, sent.data


def review_by_hand(client: HttpClient, claim_id: str, *, failure: str) -> None:
    """Type what nobody could read for the Adjuster, and submit it."""
    path = f"/claims/{claim_id}"
    unread = client.send(HTTPMethod.GET, path)
    assert unread.json["state"] == "awaiting_review"
    assert (unread.json["extraction_failure"], unread.json["fields"]) == (failure, [])
    typed = {
        "policy_number": "TX 8765 4321",
        "policyholder_name": "Marisol Vance",
        "property_state": "tx",
        "date_of_loss": "04/29/2026",
        "net_amount_claimed": "$60,790.55",
    }
    assert set(unread.json["required_fields"]) == set(typed)

    too_early = submit_review(client, claim_id, {})
    submitted = submit_review(client, claim_id, typed)
    reviewed = client.send(HTTPMethod.GET, path)

    assert too_early.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert {error["path"] for error in too_early.json["errors"]} == {
        f"/fields/{field}" for field in typed
    }
    assert submitted.status == HTTPStatus.OK, submitted.json
    assert submitted.json["state"] == reviewed.json["state"] == "reviewed"
    final = {field["field"]: field["value"] for field in reviewed.json["reviewed"]}
    assert {field: value for field, value in final.items() if value is not None} == {
        "policy_number": "TX87654321",
        "policyholder_name": "Marisol Vance",
        "property_state": "TX",
        "date_of_loss": "2026-04-29",
        "net_amount_claimed": "60790.55",
    }


def save_and_reload_a_sheet(client: HttpClient, claim_id: str) -> None:
    """Fill in the settlement sheet of a Reviewed Claim, then find it as it was."""
    path = f"/claims/{claim_id}/settlement"
    facts = {
        "full_replacement_cost_cents": 31_000_000,
        "below_floor_limits": "no",
        "coverage_a_limit_cents": 25_000_000,
        "coverage_a_deductible_cents": 125_000,
        "coverage_b_limit_cents": None,
        "coverage_b_deductible_cents": None,
        "building_type": "single_family",
        "occupancy": "principal_residence",
    }
    flooring = {
        "id": str(uuid.uuid4()),
        "description": "Vinyl plank flooring, 620 sq ft",
        "location": "living_area",
        "replacement_cost_cents": 690_000,
        "age_years": 4,
        "condition_note": None,
    }

    empty = client.send(HTTPMethod.GET, path)
    typed = {"revision": 0, "items": [flooring], "facts": facts}
    saved = client.send(HTTPMethod.PUT, f"{path}/sheet", body=typed)
    stale = client.send(HTTPMethod.PUT, f"{path}/sheet", body={**typed, "items": []})
    reloaded = client.send(HTTPMethod.GET, path)

    assert (empty.status, empty.json["sheet"]["revision"]) == (HTTPStatus.OK, 0)
    assert saved.status == HTTPStatus.OK, saved.json
    assert reloaded.json["sheet"] == {
        "revision": 1,
        "items": [flooring],
        "facts": facts,
    }
    assert (stale.status, stale.json["type"]) == (HTTPStatus.CONFLICT, "Conflict")


def attach_document(client: HttpClient, claim_id: str) -> dict[str, Any]:
    """Ask twice for one upload, as a browser whose first answer got lost."""
    path, key = f"/claims/{claim_id}/proof-of-loss", str(uuid.uuid4())

    granted = client.send(HTTPMethod.POST, path, key=key)
    again = client.send(HTTPMethod.POST, path, key=key)
    waiting = client.send(HTTPMethod.GET, f"/claims/{claim_id}").json

    assert granted.status == HTTPStatus.CREATED, granted.json
    assert again.json["upload_id"] == granted.json["upload_id"]
    assert (waiting["state"], waiting["upload_id"]) == (
        "opened",
        granted.json["upload_id"],
    )
    return granted.json


def submit_review(
    client: HttpClient, claim_id: str, corrections: Mapping[str, str]
) -> Answer:
    """Accept every field but the corrected ones.

    The tests open Claims about the same few losses, so there may be a Likely
    Duplicate, which is always checked here.
    """
    decisions = {
        field: {"decision": "correct", "value": corrections[field]}
        if field in corrections
        else {"decision": "accept"}
        for field in get_args(FieldKey.__value__)
    }
    return client.send(
        HTTPMethod.POST,
        f"/claims/{claim_id}/review",
        body={"fields": decisions, "duplicate_acknowledged": True},
    )


def refuses_a_request_without_a_token(base_url: str) -> None:
    """The gateway answers this one itself, in the API's own shape."""
    answer = HttpClient(base_url=base_url, token=None).send(HTTPMethod.GET, "/claims")

    assert answer.status == HTTPStatus.UNAUTHORIZED
    assert answer.content_type == "application/problem+json"
    assert answer.json["type"] == "Forbidden"
