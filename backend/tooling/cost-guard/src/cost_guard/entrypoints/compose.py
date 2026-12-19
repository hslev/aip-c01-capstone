"""The one composition root: settings in, wired use cases out."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config

from cost_guard.adapters import IamRoles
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
    iam = IamRoles(
        client=boto3.session.Session().client("iam", config=config),
        tag_key=settings.tag_key,
        tag_value=settings.project,
        deny_policy_arn=settings.deny_policy_arn,
        denied_tag_key=settings.denied_tag_key,
        limit=asyncio.Semaphore(settings.concurrency),
    )
    return UseCases(
        engage=EngageKillSwitch(roles=iam, deny=iam),
        reset=ResetKillSwitch(roles=iam, deny=iam),
    )
