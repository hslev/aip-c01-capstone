"""Reading and saving a settlement sheet over HTTP."""

import json
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import pytest

from claims_handling.domain import Reading

from .extraction import let_extraction_finish
from .requests import BY_UPLOAD, DANA, DETAILS, SAM, call, new_key

if TYPE_CHECKING:
    from .conftest import Api
    from .requests import Reply

READ = {
    "policy_number": "TX87654321",
    "policyholder_name": "Marisol Vance",
    "property_state": "TX",
    "date_of_loss": "04/29/2026",
    "net_amount_claimed": "$60,790.55",
    "coverage_a.deductible": "$1,250.00",
}
ITEM = {
    "id": "0b6f8f0e-6f1c-4b36-9a53-5f1f5c1d2a01",
    "description": "Vinyl plank flooring, 620 sq ft",
    "location": "living_area",
    "replacement_cost_cents": 690_000,
    "age_years": 4,
    "condition_note": None,
}
NO_FACTS = {
    "full_replacement_cost_cents": None,
    "below_floor_limits": "unknown",
    "coverage_a_limit_cents": None,
    "coverage_a_deductible_cents": None,
    "coverage_b_limit_cents": None,
    "coverage_b_deductible_cents": None,
    "building_type": None,
    "occupancy": None,
}


def _sheet(
    *, revision: int = 0, items: object = (ITEM,), **facts: object
) -> dict[str, Any]:
    return {"revision": revision, "items": items, "facts": {**NO_FACTS, **facts}}


@pytest.fixture
def claim(api: Api) -> str:
    """The path of a Reviewed Claim."""
    opened = call(api.handler, "POST", "/claims", body=BY_UPLOAD, key=new_key())
    let_extraction_finish(
        api.claims,
        opened.json,
        {key: Reading(raw=raw, confidence=None) for key, raw in READ.items()},
    )
    path = f"/claims/{opened.json['claim_id']}"
    fields = [f["field"] for f in call(api.handler, "GET", path).json["fields"]]
    decisions = {"fields": {key: {"decision": "accept"} for key in fields}}
    submitted = call(api.handler, "POST", f"{path}/review", body=decisions)
    assert submitted.status == HTTPStatus.OK
    return path


def _save(api: Api, claim: str, body: object, *, sub: str = DANA) -> Reply:
    return call(api.handler, "PUT", f"{claim}/settlement/sheet", body=body, sub=sub)


def test_a_saved_sheet_is_what_the_next_answer_shows(api: Api, claim: str) -> None:
    """The slice in three requests."""
    empty = call(api.handler, "GET", f"{claim}/settlement")
    saved = _save(
        api, claim, _sheet(full_replacement_cost_cents=31_000_000, occupancy=None)
    )
    after = call(api.handler, "GET", f"{claim}/settlement")

    assert (empty.status, empty.json) == (
        200,
        {"sheet": {"revision": 0, "items": [], "facts": NO_FACTS}, "warnings": []},
    )
    assert (saved.status, saved.json) == (
        200,
        {
            "sheet": {
                "revision": 1,
                "items": [ITEM],
                "facts": {**NO_FACTS, "full_replacement_cost_cents": 31_000_000},
            },
            "warnings": [],
        },
    )
    assert after.json == saved.json


def test_an_old_revision_is_a_conflict_unless_nothing_would_change(
    api: Api, claim: str
) -> None:
    """The second is a retry whose first answer got lost."""
    other = {**ITEM, "description": "Desk"}

    answers = [
        _save(api, claim, _sheet()),
        _save(api, claim, _sheet()),
        _save(api, claim, _sheet(items=[other])),
        _save(api, claim, _sheet(items=[other], revision=1)),
    ]

    assert [a.status for a in answers] == [200, 200, 409, 200]
    assert answers[2].json["type"] == "Conflict"
    revisions = [
        a.json["sheet"]["revision"] for a in answers if a.status == HTTPStatus.OK
    ]
    assert revisions == [1, 1, 2]


@pytest.mark.parametrize(
    ("body", "path", "code"),
    [
        (_sheet(items=[{**ITEM, "description": " "}]), "/items/0/description", None),
        (
            _sheet(items=[{**ITEM, "description": "a\0b"}]),
            "/items/0/description",
            "unparsable",
        ),
        (
            _sheet(items=[{**ITEM, "description": "x" * 301}]),
            "/items/0/description",
            "string_too_long",
        ),
        (
            _sheet(items=[{**ITEM, "condition_note": ""}]),
            "/items/0/condition_note",
            None,
        ),
        (
            _sheet(items=[{**ITEM, "location": None}]),
            "/items/0/location",
            "literal_error",
        ),
        (
            _sheet(items=[{**ITEM, "replacement_cost_cents": 0}]),
            "/items/0/replacement_cost_cents",
            "greater_than_equal",
        ),
        (
            _sheet(items=[{**ITEM, "replacement_cost_cents": 1_000_000_001}]),
            "/items/0/replacement_cost_cents",
            "less_than_equal",
        ),
        (
            _sheet(items=[{**ITEM, "replacement_cost_cents": 10.5}]),
            "/items/0/replacement_cost_cents",
            "int_type",
        ),
        (
            _sheet(items=[ITEM, {**ITEM, "age_years": 151}]),
            "/items/1/age_years",
            "less_than_equal",
        ),
        (_sheet(items=[ITEM, ITEM]), "/items/1/id", "duplicate"),
        (_sheet(items=[ITEM] * 31), "/items", "too_long"),
        (
            _sheet(coverage_a_limit_cents=-1),
            "/facts/coverage_a_limit_cents",
            "greater_than_equal",
        ),
        (_sheet(occupancy="castle"), "/facts/occupancy", "literal_error"),
        (
            _sheet(coverage_a_deductible_cents=0),
            "/facts/coverage_a_deductible_cents",
            "already_reviewed",
        ),
        ({**_sheet(), "revision": None}, "/revision", "int_type"),
    ],
)
def test_a_value_that_cant_be_accepted_is_named(
    api: Api, claim: str, body: object, path: str, code: str | None
) -> None:
    """The page marks the field, and nothing of the request is stored."""
    reply = _save(api, claim, body)

    assert (reply.status, reply.json["type"]) == (422, "InvalidInput")
    assert reply.json["errors"] == [
        {"path": path, "code": code or "string_pattern_mismatch"}
    ]
    after = call(api.handler, "GET", f"{claim}/settlement")
    assert after.json["sheet"]["revision"] == 0


def test_only_a_reviewed_claim_has_a_sheet_to_change(api: Api) -> None:
    """Before that there is an empty one to read."""
    opened = call(api.handler, "POST", "/claims", body=DETAILS, key=new_key())
    path = f"/claims/{opened.json['claim_id']}"

    assert _save(api, path, _sheet()).status == HTTPStatus.CONFLICT
    assert call(api.handler, "GET", f"{path}/settlement").json["sheet"]["items"] == []


def test_a_sheet_is_its_adjusters_own(api: Api, claim: str) -> None:
    """Another Adjuster's Claim is a 404; another role can't work with Claims."""
    path = f"{claim}/settlement"
    foreign = [
        call(api.handler, "GET", path, sub=SAM),
        _save(api, claim, _sheet(), sub=SAM),
    ]
    other_role = [
        call(api.handler, "GET", path, groups="manager"),
        call(api.handler, "PUT", f"{path}/sheet", body=_sheet(), groups="manager"),
    ]

    assert [reply.status for reply in foreign] == [404, 404]
    assert [reply.status for reply in other_role] == [403, 403]


def test_a_full_sheet_of_long_texts_fits_into_a_request(api: Api, claim: str) -> None:
    """Thirty items at every limit, in an alphabet that takes two bytes a letter."""
    items = [
        {
            **ITEM,
            "id": f"0b6f8f0e-6f1c-4b36-9a53-5f1f5c1d2a{number:02}",
            "description": "ű" * 300,
            "condition_note": "ű" * 300,
        }
        for number in range(30)
    ]

    body = json.dumps(_sheet(items=items), ensure_ascii=False)

    assert _save(api, claim, body).status == HTTPStatus.OK
