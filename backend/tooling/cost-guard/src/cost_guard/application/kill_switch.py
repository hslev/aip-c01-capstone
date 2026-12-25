"""Engage and reset the spending kill switch."""

import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

from cost_guard.application.ports import (
    BlockReason,
    DenyBlockedError,
    DenyPolicy,
    RoleDirectory,
    SensitiveDataDiscovery,
    UpstreamError,
)
from cost_guard.domain import roles_to_deny, roles_to_release

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable


@dataclass(frozen=True, slots=True, kw_only=True)
class EngageCommand:
    """Deny every project role except ``excluded_roles``."""

    excluded_roles: frozenset[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class BlockedRole:
    """A role the switch could not change, and why a person must step in."""

    role: str
    reason: BlockReason


@dataclass(frozen=True, slots=True, kw_only=True)
class KillSwitchResult:
    """What a run changed, and what it left undone.

    ``failed`` roles and ``discovery_failed`` (Macie) are worth a retry;
    ``blocked`` roles need a person.
    """

    changed: tuple[str, ...]
    failed: tuple[str, ...]
    blocked: tuple[BlockedRole, ...] = ()
    discovery_failed: bool = False

    @property
    def complete(self) -> bool:
        """Whether nothing is left to retry or to fix by hand."""
        return not (self.failed or self.blocked or self.discovery_failed)


@dataclass(frozen=True, slots=True, kw_only=True)
class EngageKillSwitch:
    """Deny every project role that isn't excluded, then pause Macie."""

    roles: RoleDirectory
    deny: DenyPolicy
    discovery: SensitiveDataDiscovery

    async def __call__(self, cmd: EngageCommand) -> KillSwitchResult:
        """Deny the roles first; no failure stops, or undoes, the rest."""
        targets = roles_to_deny(
            await self.roles.list_project_roles(), cmd.excluded_roles
        )
        denied = await _apply_to_each(targets, self.deny.attach)
        return await _then(denied, self.discovery.pause)


@dataclass(frozen=True, slots=True, kw_only=True)
class ResetCommand:
    """Lift the deny from every project role (manual reset only)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ResetKillSwitch:
    """Release every project role, excluded or not, then turn Macie back on."""

    roles: RoleDirectory
    deny: DenyPolicy
    discovery: SensitiveDataDiscovery

    async def __call__(self, cmd: ResetCommand) -> KillSwitchResult:  # noqa: ARG002 -- use cases take a command even when it has no fields (expires 2027-12-31)
        """Restore the roles; detaching from a role without the deny is harmless."""
        targets = roles_to_release(await self.roles.list_project_roles())
        released = await _apply_to_each(targets, self.deny.detach)
        return await _then(released, self.discovery.resume)


async def _then(
    roles: KillSwitchResult, change_discovery: Callable[[], Awaitable[None]]
) -> KillSwitchResult:
    try:
        await change_discovery()
    except UpstreamError:
        return replace(roles, discovery_failed=True)
    return roles


async def _apply_to_each(
    roles: list[str], change: Callable[[str], Awaitable[None]]
) -> KillSwitchResult:
    # The adapter bounds concurrency; failures are collected, not raised, so a
    # TaskGroup never cancels the remaining roles.
    async def attempt(role: str) -> Literal["changed", "failed"] | BlockedRole:
        try:
            await change(role)
        except UpstreamError:
            return "failed"
        except DenyBlockedError as blocked:
            return BlockedRole(role=role, reason=blocked.reason)
        return "changed"

    async with asyncio.TaskGroup() as tg:
        tasks = {role: tg.create_task(attempt(role)) for role in roles}
    outcomes = {role: task.result() for role, task in tasks.items()}
    return KillSwitchResult(
        changed=tuple(r for r, o in outcomes.items() if o == "changed"),
        failed=tuple(r for r, o in outcomes.items() if o == "failed"),
        blocked=tuple(o for o in outcomes.values() if isinstance(o, BlockedRole)),
    )
