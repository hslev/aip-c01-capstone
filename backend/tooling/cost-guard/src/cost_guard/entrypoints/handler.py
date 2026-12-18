"""The Lambda handler: ``cost_guard.entrypoints.handler.handler``.

Events:
    SNS records (the budget's 100 % actual alarm): engage the kill switch.
    ``{"action": "reset"}`` (direct invoke, the manual reset): lift the deny.

A run where any role failed raises, so the async invoke is retried; both actions
are idempotent.
"""

import logging
import os
from typing import TYPE_CHECKING, Any

from capstone_platform import HandlerRunner
from cost_guard.application import EngageCommand, KillSwitchResult, ResetCommand
from cost_guard.entrypoints.compose import UseCases, compose
from cost_guard.entrypoints.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Mapping

_log = logging.getLogger(__name__)


class KillSwitchIncompleteError(RuntimeError):
    """Some roles could not be changed; the invocation fails so it is retried."""


class CostGuardHandler:
    """Settings, loop and use cases for one execution environment."""

    def __init__(self, *, env: Mapping[str, str]) -> None:
        """Parse settings now; build clients lazily on the first invocation.

        Raises:
            InvalidSettingsError: the environment is misconfigured.
        """
        self._settings = Settings.from_env(env)
        self._runner = HandlerRunner(max_workers=self._settings.concurrency)
        self._use_cases: UseCases | None = None

    def __call__(self, event: Mapping[str, Any], _context: object) -> dict[str, Any]:
        """Engage on a budget alarm, reset on ``{"action": "reset"}``."""
        action = _action_of(event)
        result = self._runner.run(self._run(action))
        _log.info(
            "cost-guard %s",
            action,
            extra={"changed": len(result.changed), "failed": len(result.failed)},
        )
        if result.failed:
            msg = f"cost-guard {action} failed for roles: {', '.join(result.failed)}"
            raise KillSwitchIncompleteError(msg)
        return {"action": action, "changed": list(result.changed), "failed": []}

    def close(self) -> None:
        """Shut the event loop down (tests only)."""
        self._runner.close()

    async def _run(self, action: str) -> KillSwitchResult:
        if self._use_cases is None:
            self._use_cases = compose(self._settings)
        if action == "reset":
            return await self._use_cases.reset(ResetCommand())
        return await self._use_cases.engage(
            EngageCommand(excluded_roles=self._settings.excluded_roles)
        )


def _action_of(event: Mapping[str, Any]) -> str:
    if event.get("action") == "reset":
        return "reset"
    records = event.get("Records")
    if isinstance(records, list) and any(
        isinstance(r, dict) and r.get("EventSource") == "aws:sns" for r in records
    ):
        return "engage"
    msg = "unrecognised event: expected SNS records or {'action': 'reset'}"
    raise ValueError(msg)


_handler: CostGuardHandler | None = None


def handler(event: Mapping[str, Any], context: object) -> dict[str, Any]:
    """Lambda entry point; settings are read on the first (cold) invocation."""
    global _handler  # noqa: PLW0603 -- one handler per execution environment, built lazily so importing needs no env (expires 2027-12-31)
    if _handler is None:
        _handler = CostGuardHandler(env=os.environ)
    return _handler(event, context)
