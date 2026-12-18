"""Lambda entry point for cost-guard and its composition root."""

from cost_guard.entrypoints.handler import (
    CostGuardHandler,
    KillSwitchIncompleteError,
    handler,
)
from cost_guard.entrypoints.settings import (
    DEFAULT_POLICY_NAME,
    InvalidSettingsError,
    Settings,
    load_settings,
)

__all__ = [
    "DEFAULT_POLICY_NAME",
    "CostGuardHandler",
    "InvalidSettingsError",
    "KillSwitchIncompleteError",
    "Settings",
    "handler",
    "load_settings",
]
