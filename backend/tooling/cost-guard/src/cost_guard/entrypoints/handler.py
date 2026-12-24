"""The Lambda handler: ``cost_guard.entrypoints.handler.handler``.

Events:
    SNS records (the budget's 100 % actual alarm): engage the kill
        switch, which denies the project roles and then pauses Macie.
    ``{"action": "reset"}`` (direct invoke, the manual reset): lift the deny
        and turn Macie back on.

A run where a role failed or was blocked, or Macie failed, raises, so the async
invoke is retried (both actions are idempotent) and the failure is visible.
A blocked role (managed-policy quota full, legacy inline deny) needs a person; the
error names the reason.
"""

import logging
from typing import TYPE_CHECKING, Any, Literal

from capstone_platform import HandlerRunner, configure_logging
from cost_guard.application import EngageCommand, KillSwitchResult, ResetCommand
from cost_guard.entrypoints.compose import UseCases, compose
from cost_guard.entrypoints.settings import load_settings

if TYPE_CHECKING:
    from collections.abc import Mapping

    from cost_guard.entrypoints.settings import Settings

_log = logging.getLogger(__name__)

type Action = Literal["engage", "reset"]


class KillSwitchIncompleteError(RuntimeError):
    """Not everything could be changed; the invocation fails so it is retried."""

    @classmethod
    def of(cls, action: Action, result: KillSwitchResult) -> KillSwitchIncompleteError:
        """Name every failed role, every blocked one with its reason, and Macie."""
        undone = [
            *(f"role {role}" for role in result.failed),
            *(f"role {b.role} ({b.reason})" for b in result.blocked),
            *(["Macie"] if result.discovery_failed else []),
        ]
        return cls(f"cost-guard {action} left undone: {', '.join(undone)}")


class CostGuardHandler:
    """Settings, loop and use cases for one execution environment."""

    def __init__(self, *, settings: Settings) -> None:
        """Keep the settings; build clients lazily on the first invocation."""
        self._settings = settings
        self._runner = HandlerRunner(max_workers=self._settings.concurrency)
        self._use_cases: UseCases | None = None

    def __call__(self, event: Mapping[str, Any], _context: object) -> dict[str, Any]:
        """Engage on a budget alarm, reset on ``{"action": "reset"}``."""
        action = _action_of(event)
        result = self._runner.run(self._run(action))
        _log.info(
            "cost-guard run finished",
            extra={
                "operation": action,
                "changed": len(result.changed),
                "failed": len(result.failed),
                "blocked": len(result.blocked),
                "discovery_failed": result.discovery_failed,
            },
        )
        if not result.complete:
            raise KillSwitchIncompleteError.of(action, result)
        return {"action": action, "changed": list(result.changed), "failed": []}

    def close(self) -> None:
        """Shut the event loop down (tests only)."""
        self._runner.close()

    async def _run(self, action: Action) -> KillSwitchResult:
        if self._use_cases is None:
            self._use_cases = compose(self._settings)
        match action:
            case "reset":
                return await self._use_cases.reset(ResetCommand())
            case "engage":
                return await self._use_cases.engage(
                    EngageCommand(excluded_roles=self._settings.excluded_roles)
                )


def _action_of(event: Mapping[str, Any]) -> Action:
    if event.get("action") == "reset":
        return "reset"
    records = event.get("Records")
    if isinstance(records, list) and any(
        isinstance(r, dict) and r.get("EventSource") == "aws:sns" for r in records
    ):
        return "engage"
    msg = "unrecognised event: expected SNS records or {'action': 'reset'}"
    raise ValueError(msg)


configure_logging(
    service="cost-guard",
    first_party=["cost_guard", "capstone_platform"],
    fields=["changed", "failed", "blocked", "discovery_failed"],
)
_handler: CostGuardHandler | None = None


def handler(event: Mapping[str, Any], context: object) -> dict[str, Any]:
    """Lambda entry point; settings are read on the first (cold) invocation.

    Raises:
        InvalidSettingsError: the environment is misconfigured.
    """
    global _handler  # noqa: PLW0603 -- one handler per execution environment, built lazily so importing needs no env (expires 2027-12-31)
    if _handler is None:
        _handler = CostGuardHandler(settings=load_settings())
    return _handler(event, context)
