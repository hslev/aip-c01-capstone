"""``SensitiveDataDiscovery`` behaves the same in the fake and on Macie's API.

One contract suite, run over the in-memory fake the use-case tests use and over
the real ``MacieSession`` adapter on a local Macie API (moto can't pause one).
"""

import asyncio
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, override

import boto3
import pytest
from botocore.config import Config

from cost_guard.adapters import MacieSession
from cost_guard.application import UpstreamError

from .fakes import InMemoryMacie
from .macie_api import MacieApi, serve_macie

if TYPE_CHECKING:
    from collections.abc import Iterator

    from cost_guard.application import SensitiveDataDiscovery


class MacieWorld(ABC):
    """An account the port acts on, plus ways to arrange and observe it."""

    discovery: SensitiveDataDiscovery

    @abstractmethod
    def status(self) -> str:
        """``ENABLED`` or ``PAUSED``."""

    @abstractmethod
    def never_enable(self) -> None:
        """Make it an account that has no Macie."""

    @abstractmethod
    def break_down(self) -> None:
        """Make every change fail the way an outage would."""


class FakeWorld(MacieWorld):
    """The in-memory fake."""

    def __init__(self) -> None:
        """Start from an account whose Macie is on."""
        self.fake = InMemoryMacie()
        self.discovery = self.fake

    @override
    def status(self) -> str:
        return self.fake.status

    @override
    def never_enable(self) -> None:
        self.fake.status = "NOT_ENABLED"

    @override
    def break_down(self) -> None:
        self.fake.failing = True


class ApiWorld(MacieWorld):
    """The real adapter against a local Macie API."""

    def __init__(self, api: MacieApi) -> None:
        """Build the adapter the way ``compose`` does, minus the tuning."""
        self.api = api
        self.discovery = MacieSession(
            client=boto3.session.Session().client(
                "macie2",
                endpoint_url=api.url,
                config=Config(retries={"total_max_attempts": 1}),
            ),
            limit=asyncio.Semaphore(1),
        )

    @override
    def status(self) -> str:
        return self.api.status

    @override
    def never_enable(self) -> None:
        self.api.behaviour = "not-enabled"

    @override
    def break_down(self) -> None:
        self.api.behaviour = "down"


class SensitiveDataDiscoveryContract:
    """The contract; subclasses supply the world."""

    @pytest.fixture
    def world(self) -> MacieWorld:
        """The implementation under test."""
        raise NotImplementedError

    async def test_pause_twice_then_resume_twice_is_harmless(
        self, world: MacieWorld
    ) -> None:
        """A redelivered alarm or a repeated reset must not fail."""
        await world.discovery.pause()
        await world.discovery.pause()
        assert world.status() == "PAUSED"

        await world.discovery.resume()
        await world.discovery.resume()
        assert world.status() == "ENABLED"

    async def test_an_account_without_macie_has_nothing_to_pause(
        self, world: MacieWorld
    ) -> None:
        """The guard is applied before Macie is, and must work there too."""
        world.never_enable()

        await world.discovery.pause()
        await world.discovery.resume()

    async def test_an_outage_is_an_upstream_error_naming_macie(
        self, world: MacieWorld
    ) -> None:
        """The use case reports it, and must not take it for a role's failure."""
        world.break_down()

        with pytest.raises(UpstreamError) as caught:
            await world.discovery.pause()

        assert (caught.value.dependency, caught.value.role) == ("macie", None)


class TestInMemoryMacie(SensitiveDataDiscoveryContract):
    """The fake honours the contract."""

    @pytest.fixture
    @override
    def world(self) -> MacieWorld:
        return FakeWorld()


# Building a botocore client takes seconds under a full parallel `check`: the
# moto tests' budget, set explicitly.
@pytest.mark.timeout(30)
class TestMacieSession(SensitiveDataDiscoveryContract):
    """The adapter honours the contract on Macie's wire format."""

    @pytest.fixture
    def api(self) -> Iterator[MacieApi]:
        """A Macie API of this test's own."""
        with serve_macie() as api:
            yield api

    @pytest.fixture
    @override
    def world(self, api: MacieApi) -> MacieWorld:
        return ApiWorld(api)

    async def test_a_missing_iam_right_is_not_taken_for_an_account_without_macie(
        self, world: MacieWorld, api: MacieApi
    ) -> None:
        """Macie answers both with the same error code; only one is harmless."""
        api.behaviour = "no-right"

        with pytest.raises(UpstreamError):
            await world.discovery.pause()
