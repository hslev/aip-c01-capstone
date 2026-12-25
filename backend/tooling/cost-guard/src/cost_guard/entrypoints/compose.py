"""The one composition root: settings in, wired use cases out."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config

from cost_guard.adapters import IamRoles, MacieSession
from cost_guard.application import EngageKillSwitch, ResetKillSwitch

if TYPE_CHECKING:
    from cost_guard.entrypoints.settings import Settings


@dataclass(frozen=True, slots=True, kw_only=True)
class UseCases:
    """Everything the handler can run."""

    engage: EngageKillSwitch
    reset: ResetKillSwitch


def compose(settings: Settings) -> UseCases:
    """Build the client and adapters once per cold start, on the runner's loop.

    ``settings.concurrency`` sizes the semaphore and the connection pool here and
    the executor in the handler, so the three always agree.
    """
    config = Config(
        max_pool_connections=settings.concurrency,
        connect_timeout=3,
        read_timeout=10,
        retries={"mode": "standard", "total_max_attempts": 3},
    )
    session = boto3.session.Session()
    iam = IamRoles(
        client=session.client("iam", config=config),
        tag_key=settings.tag_key,
        tag_value=settings.project,
        deny_policy_arn=settings.deny_policy_arn,
        denied_tag_key=settings.denied_tag_key,
        limit=asyncio.Semaphore(settings.concurrency),
    )
    macie = MacieSession(
        # Two attempts of at most 7 s each: a Macie that doesn't answer leaves the
        # function (60 s) its time for the roles, and the run is retried anyway.
        client=session.client(
            "macie2",
            config=Config(
                max_pool_connections=settings.concurrency,
                connect_timeout=2,
                read_timeout=5,
                retries={"mode": "standard", "total_max_attempts": 2},
            ),
        ),
        limit=asyncio.Semaphore(settings.concurrency),
    )
    return UseCases(
        engage=EngageKillSwitch(roles=iam, deny=iam, discovery=macie),
        reset=ResetKillSwitch(roles=iam, deny=iam, discovery=macie),
    )
