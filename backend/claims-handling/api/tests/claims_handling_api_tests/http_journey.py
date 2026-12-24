"""The slice over real HTTP, the same against Floci and against the deployed site."""

import json
import time
import uuid
from dataclasses import dataclass
from http import HTTPMethod, HTTPStatus
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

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
    token: str | None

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


def refuses_a_request_without_a_token(base_url: str) -> None:
    """The gateway answers this one itself, in the API's own shape."""
    answer = HttpClient(base_url=base_url, token=None).send(HTTPMethod.GET, "/claims")

    assert answer.status == HTTPStatus.UNAUTHORIZED
    assert answer.content_type == "application/problem+json"
    assert answer.json["type"] == "Forbidden"
