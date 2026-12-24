"""The ``Claims`` port behaves the same in memory and on Postgres."""

import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import TYPE_CHECKING, override

import pytest

from capstone_platform.named_queries import load_queries
from claims_handling.adapters import InMemoryClaims
from claims_handling.adapters.postgres import QUERIES, PostgresClaims
from claims_handling.application import (
    ClaimAlreadyOpenedError,
    ClaimId,
    ClaimNotFoundError,
)

from .builders import ADJUSTER, OTHER_ADJUSTER, new_claim

if TYPE_CHECKING:
    from capstone_platform.data_api import DataApi
    from claims_handling.application import Claims


class ClaimsContract(ABC):
    """What every implementation of ``Claims`` does."""

    @abstractmethod
    @pytest.fixture
    def claims(self) -> Claims:
        """The implementation under test, holding no Claims."""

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


class TestInMemoryClaims(ClaimsContract):
    """The fake that every use-case and entrypoint test runs on."""

    @override
    @pytest.fixture
    def claims(self) -> Claims:
        """An empty fake."""
        return InMemoryClaims()


@pytest.mark.integration
class TestPostgresClaims(ClaimsContract):
    """The real adapter, on Postgres behind Floci's Data API."""

    @override
    @pytest.fixture
    def claims(self, claims_database: DataApi) -> Claims:
        """The adapter on this test's own migrated database."""
        return PostgresClaims(database=claims_database, queries=load_queries(QUERIES))
