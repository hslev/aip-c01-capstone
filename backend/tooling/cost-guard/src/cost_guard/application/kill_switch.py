"""Engage and reset the spending kill switch."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cost_guard.application.ports import DenyPolicy, RoleDirectory, UpstreamError
from cost_guard.domain import roles_to_deny, roles_to_release

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable


@dataclass(frozen=True, slots=True, kw_only=True)
class EngageCommand:
    """Deny every project role except ``excluded_roles``."""

    excluded_roles: frozenset[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class KillSwitchResult:
    """Which roles were changed, and which failed (to be retried)."""

    changed: tuple[str, ...]
    failed: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class EngageKillSwitch:
    """Attach the deny-all policy to every project role that isn't excluded."""

    roles: RoleDirectory
    deny: DenyPolicy

    async def __call__(self, cmd: EngageCommand) -> KillSwitchResult:
        """Deny the roles; one role failing never stops the others."""
        targets = roles_to_deny(
            await self.roles.list_project_roles(), cmd.excluded_roles
        )
        return await _apply_to_each(targets, self.deny.attach)


@dataclass(frozen=True, slots=True, kw_only=True)
class ResetCommand:
    """Lift the deny from every project role (manual reset only)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ResetKillSwitch:
    """Detach the deny-all policy from every project role, excluded or not."""

    roles: RoleDirectory
    deny: DenyPolicy

    async def __call__(self, cmd: ResetCommand) -> KillSwitchResult:  # noqa: ARG002 -- use cases take a command even when it has no fields (expires 2027-12-31)
        """Restore the roles; detaching from a role without the deny is harmless."""
        targets = roles_to_release(await self.roles.list_project_roles())
        return await _apply_to_each(targets, self.deny.detach)


async def _apply_to_each(
    roles: list[str], change: Callable[[str], Awaitable[None]]
) -> KillSwitchResult:
    # The adapter bounds concurrency; failures are collected, not raised, so a
    # TaskGroup never cancels the remaining roles.
    async def attempt(role: str) -> bool:
        try:
            await change(role)
        except UpstreamError:
            return False
        return True

    async with asyncio.TaskGroup() as tg:
        tasks = {role: tg.create_task(attempt(role)) for role in roles}
    return KillSwitchResult(
        changed=tuple(r for r, t in tasks.items() if t.result()),
        failed=tuple(r for r, t in tasks.items() if not t.result()),
    )
