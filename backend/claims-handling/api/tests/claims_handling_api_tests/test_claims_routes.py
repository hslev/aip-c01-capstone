"""Opening and reading Claims over HTTP."""

import json
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, get_args

import pytest
from botocore.exceptions import EndpointConnectionError

from claims_handling.application import ClaimsUnavailableError
from contracts.claims_handling.api import Region

from .conftest import TABLE
from .requests import DANA, DETAILS, SAM, call, new_key

if TYPE_CHECKING:
    from .conftest import Api
    from .requests import Reply


def _as_listed(opened: Reply) -> dict[str, Any]:
    # The list has no grants: one is for whoever is uploading right now.
    return {key: value for key, value in opened.json.items() if key != "upload"}


def test_a_claim_opened_by_form_is_in_its_openers_list(api: Api) -> None:
    """The slice in one test: open, then see it in My Claims."""
    opened = call(api.handler, "POST", "/claims", body=DETAILS, key=new_key())
    page = call(api.handler, "GET", "/claims")

    assert opened.status == HTTPStatus.CREATED
    assert opened.json["state"] == "opened"
    assert opened.json["claim_number"].endswith("-000001")
    assert opened.json["opened_at"].endswith("Z")
    assert opened.json["policyholder_name"] is None
    assert opened.headers["Location"] == f"/api/claims/{opened.json['claim_id']}"
    assert opened.json["upload"] is None
    assert page.json == {"claims": [_as_listed(opened)], "next_cursor": None}


def test_a_retry_with_the_same_key_opens_one_claim(api: Api) -> None:
    """A double click and a lost response both arrive as the same request again."""
    key = new_key()

    first = call(api.handler, "POST", "/claims", body=DETAILS, key=key)
    again = call(api.handler, "POST", "/claims", body=DETAILS, key=key)

    assert (again.status, again.json) == (201, first.json)
    assert len(call(api.handler, "GET", "/claims").json["claims"]) == 1


def test_a_key_is_kept_for_a_day_without_the_claimants_details(api: Api) -> None:
    """The table outlives the request, so it must hold nothing personal."""
    call(api.handler, "POST", "/claims", body=DETAILS, key=new_key())

    (item,) = api.dynamodb.scan(TableName=TABLE)["Items"]
    kept_ms = int(item["in_progress_expiration"]["N"])

    assert int(item["expiration"]["N"]) - kept_ms / 1000 == pytest.approx(
        24 * 60 * 60 - 10, abs=2
    )
    assert DETAILS["policy_number"] not in json.dumps(item)
    assert set(json.loads(item["data"]["S"])) == {"created_id"}


def test_two_adjusters_may_send_the_same_key(api: Api) -> None:
    """One Adjuster's key must never lead to another's Claim."""
    key = new_key()

    dana = call(api.handler, "POST", "/claims", body=DETAILS, key=key, sub=DANA)
    sam = call(api.handler, "POST", "/claims", body=DETAILS, key=key, sub=SAM)

    assert dana.json["claim_id"] != sam.json["claim_id"]


def test_a_key_sent_with_other_details_is_refused(api: Api) -> None:
    """Answering with the first Claim would look as if the second had been opened."""
    key = new_key()
    call(api.handler, "POST", "/claims", body=DETAILS, key=key)

    reply = call(
        api.handler, "POST", "/claims", body={**DETAILS, "region": "TX"}, key=key
    )

    assert reply.status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert reply.json["errors"] == [
        {"path": "/header/Idempotency-Key", "code": "reused"}
    ]


def test_a_failed_open_may_be_retried_with_the_same_key(api: Api) -> None:
    """The first request of the day wakes the database and fails; the next one works."""
    key = new_key()
    api.claims.unavailable = ClaimsUnavailableError(dependency="aurora")
    asleep = call(api.handler, "POST", "/claims", body=DETAILS, key=key)
    api.claims.unavailable = None
    awake = call(api.handler, "POST", "/claims", body=DETAILS, key=key)

    assert (asleep.status, asleep.json["type"]) == (503, "Unavailable")
    assert awake.status == HTTPStatus.CREATED


def test_a_retry_finds_the_claim_whose_answer_was_lost(api: Api) -> None:
    """The client saw 503 and retries by itself, so this must not open a second."""
    key = new_key()
    api.claims.lose_next_answer = True

    lost = call(api.handler, "POST", "/claims", body=DETAILS, key=key)
    again = call(api.handler, "POST", "/claims", body=DETAILS, key=key)

    assert (lost.status, again.status) == (503, 201)
    assert call(api.handler, "GET", "/claims").json["claims"] == [_as_listed(again)]


def test_an_opened_claim_is_answered_even_if_its_key_cannot_be_saved(
    api: Api,
) -> None:
    """The Claim is open, and once the unfinished record lapses a retry gets it."""
    key = new_key()
    api.dynamodb.meta.events.register("before-call.dynamodb.UpdateItem", _unreachable)
    opened = call(api.handler, "POST", "/claims", body=DETAILS, key=key)
    api.dynamodb.meta.events.unregister("before-call.dynamodb.UpdateItem", _unreachable)

    too_soon = call(api.handler, "POST", "/claims", body=DETAILS, key=key)
    _let_the_unfinished_record_lapse(api)
    later = call(api.handler, "POST", "/claims", body=DETAILS, key=key)

    assert (opened.status, too_soon.status) == (201, 409)
    assert (later.status, later.json) == (201, opened.json)
    assert call(api.handler, "GET", "/claims").json["claims"] == [_as_listed(opened)]


def _unreachable(**_: object) -> None:
    raise EndpointConnectionError(endpoint_url="dynamodb")


def _let_the_unfinished_record_lapse(api: Api) -> None:
    (item,) = api.dynamodb.scan(TableName=TABLE)["Items"]
    api.dynamodb.put_item(
        TableName=TABLE, Item={**item, "in_progress_expiration": {"N": "0"}}
    )


def test_one_adjusters_claims_do_not_exist_for_another(api: Api) -> None:
    """Neither in the list nor by id: a 403 would confirm that the id is real."""
    opened = call(api.handler, "POST", "/claims", body=DETAILS, key=new_key(), sub=DANA)
    path = f"/claims/{opened.json['claim_id']}"

    assert call(api.handler, "GET", "/claims", sub=SAM).json["claims"] == []
    assert call(api.handler, "GET", path, sub=SAM).status == HTTPStatus.NOT_FOUND
    theirs = call(api.handler, "GET", path, sub=DANA).json
    assert theirs["claim_number"] == opened.json["claim_number"]


def test_the_list_comes_in_pages(api: Api) -> None:
    """The cursor from one response is all a client needs for the next page."""
    for _ in range(3):
        call(api.handler, "POST", "/claims", body=DETAILS, key=new_key())

    first = call(api.handler, "GET", "/claims", query={"limit": "2"})
    cursor = first.json["next_cursor"]
    rest = call(api.handler, "GET", "/claims", query={"limit": "2", "cursor": cursor})

    numbers = [
        c["claim_number"][-1] for c in first.json["claims"] + rest.json["claims"]
    ]
    assert numbers == ["3", "2", "1"]
    assert rest.json["next_cursor"] is None


@pytest.mark.parametrize("region", get_args(Region.__value__))
def test_every_region_the_contract_lists_opens_a_claim(api: Api, region: str) -> None:
    """The domain keeps its own list, which must hold every code offered here."""
    body = {**DETAILS, "region": region}

    assert (
        call(api.handler, "POST", "/claims", body=body, key=new_key()).status
        == HTTPStatus.CREATED
    )
