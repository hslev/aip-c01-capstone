"""Which roles the kill switch denies: pure rules, no I/O."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = ["roles_to_deny"]


def roles_to_deny(project_roles: Iterable[str], excluded: frozenset[str]) -> list[str]:
    """Project roles minus the excluded ones, sorted and without duplicates.

    Excluded roles (the bootstrap deploy roles and the guard's own role) keep
    working, so the account can still be fixed and the switch reset.
    """
    return sorted(set(project_roles) - excluded)
