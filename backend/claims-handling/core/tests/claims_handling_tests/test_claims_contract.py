"""The ``Claims`` port behaves the same in memory and on Postgres."""

import asyncio
import uuid
from abc import ABC, abstractmethod
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, override

import pytest
from botocore.exceptions import ReadTimeoutError

from capstone_platform.named_queries import load_queries
from claims_handling.adapters import InMemoryClaims
from claims_handling.adapters.postgres import QUERIES, PostgresClaims
from claims_handling.application import (
    ClaimAlreadyOpenedError,
    ClaimId,
    ClaimNotFoundError,
    ClaimsUnavailableError,
)

from .builders import ADJUSTER, NOON, OTHER_ADJUSTER, new_claim

if TYPE_CHECKING:
    from types_boto3_rds_data import RDSDataServiceClient

    from capstone_platform.data_api import DataApi
    from claims_handling.application import Claims


class ClaimsContract(ABC):
    """What every implementation of ``Claims`` does."""

    @abstractmethod
    @pytest.fixture
    def claims(self) -> Claims:
        """The implementation under test, holding no Claims."""

    @abstractmethod
    @pytest.fixture
    def forgetful_claims(self) -> Claims:
        """The same, but the first open is stored and its answer lost."""

    async def test_an_opened_claim_reads_back_the_same(self, claims: Claims) -> None:
        """The answer to an open is what the next read shows."""
        opened = await claims.open(new_claim())

        assert await claims.get(opened.id) == opened

    async def test_a_claim_nobody_opened_is_not_found(self, claims: Claims) -> None:
        """A correct "no" is not an outage."""
        with pytest.raises(ClaimNotFoundError):
            await claims.get(ClaimId(uuid.uuid7()))

    async def test_a_failed_open_leaves_no_gap_in_the_numbers(
        self, claims: Claims
    ) -> None:
        """A missing number would look like a Claim that somebody removed."""
        first = await claims.open(new_claim())
        with pytest.raises(ClaimAlreadyOpenedError):
            await claims.open(new_claim(claim_id=first.id))
        second = await claims.open(new_claim())

        assert [str(first.number), str(second.number)] == [
            "CLM-2026-000001",
            "CLM-2026-000002",
        ]

    async def test_a_repeated_open_returns_the_claim_it_opened(
        self, claims: Claims
    ) -> None:
        """The database outlives every other memory of the request, a year's end too."""
        first = await claims.open(new_claim(idempotency_key="k"))
        again = await claims.open(
            new_claim(idempotency_key="k", opened_at=datetime(2027, 1, 1, tzinfo=UTC))
        )

        assert again == first
        assert await _next_numbers(claims) == ["CLM-2026-000002", "CLM-2027-000001"]

    async def test_a_retry_after_a_lost_answer_returns_the_stored_claim(
        self, forgetful_claims: Claims
    ) -> None:
        """The caller saw a failure, so it can't know that the Claim is open."""
        lost = new_claim(idempotency_key="k")
        with pytest.raises(ClaimsUnavailableError):
            await forgetful_claims.open(lost)

        retried = await forgetful_claims.open(new_claim(idempotency_key="k"))

        assert (retried.id, str(retried.number)) == (lost.id, "CLM-2026-000001")
        assert await _next_numbers(forgetful_claims) == [
            "CLM-2026-000002",
            "CLM-2027-000001",
        ]

    async def test_racing_opens_with_one_key_open_one_claim(
        self, claims: Claims
    ) -> None:
        """Whichever wins, the others get its Claim and give their numbers back."""
        opened = await asyncio.gather(
            *(
                claims.open(new_claim(idempotency_key="k", opened_at=at))
                for at in [NOON, datetime(2027, 1, 1, tzinfo=UTC)] * 2
            )
        )

        (winner,) = set(opened)
        assert await claims.assigned_to(ADJUSTER, before=None, limit=9) == (winner,)
        assert await _next_numbers(claims) == [
            f"CLM-{year}-00000{2 if winner.number.year == year else 1}"
            for year in (2026, 2027)
        ]

    async def test_each_utc_year_counts_from_one(self, claims: Claims) -> None:
        """The number names its year, so years must not share a counter."""
        await claims.open(new_claim())
        next_year = await claims.open(
            new_claim(opened_at=datetime(2027, 1, 1, tzinfo=UTC))
        )

        assert str(next_year.number) == "CLM-2027-000001"

    async def test_an_adjusters_claims_come_newest_first_and_in_pages(
        self, claims: Claims
    ) -> None:
        """Only theirs, however many others lie between them."""
        mine = []
        for _ in range(3):
            mine.append(await claims.open(new_claim()))
            await claims.open(new_claim(opener=OTHER_ADJUSTER))

        first = await claims.assigned_to(ADJUSTER, before=None, limit=2)
        rest = await claims.assigned_to(ADJUSTER, before=first[-1].id, limit=2)

        assert [*first, *rest] == mine[::-1]


async def _next_numbers(claims: Claims) -> list[str]:
    # What 2026 and 2027 give next, which shows a gap or a number used twice.
    return [
        str((await claims.open(new_claim(opened_at=at))).number)
        for at in (NOON, datetime(2027, 1, 1, tzinfo=UTC))
    ]


class _LosesFirstCommitAnswer:
    """The real client, but the answer to its first commit never arrives."""

    def __init__(self, client: RDSDataServiceClient) -> None:
        self._client = client
        self._lost = False

    def __getattr__(self, name: str) -> object:
        return getattr(self._client, name)

    def commit_transaction(self, **request: str) -> object:
        answer = self._client.commit_transaction(**request)
        if not self._lost:
            self._lost = True
            raise ReadTimeoutError(endpoint_url="rds-data")
        return answer


class TestInMemoryClaims(ClaimsContract):
    """The fake that every use-case and entrypoint test runs on."""

    @override
    @pytest.fixture
    def claims(self) -> Claims:
        """An empty fake."""
        return InMemoryClaims()

    @override
    @pytest.fixture
    def forgetful_claims(self) -> Claims:
        """A fake told to lose one answer."""
        claims = InMemoryClaims()
        claims.lose_next_answer = True
        return claims


@pytest.mark.integration
class TestPostgresClaims(ClaimsContract):
    """The real adapter, on Postgres behind Floci's Data API."""

    @override
    @pytest.fixture
    def claims(self, claims_database: DataApi) -> Claims:
        """The adapter on this test's own migrated database."""
        return PostgresClaims(database=claims_database, queries=load_queries(QUERIES))

    @override
    @pytest.fixture
    def forgetful_claims(self, claims_database: DataApi) -> Claims:
        """The adapter behind a client that times out on a commit that worked."""
        lossy = _LosesFirstCommitAnswer(claims_database.client)
        return PostgresClaims(
            database=replace(claims_database, client=lossy),
            queries=load_queries(QUERIES),
        )
