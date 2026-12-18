"""Which roles the kill switch denies: pure rules, no I/O."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = ["roles_to_deny", "roles_to_release"]


def roles_to_deny(project_roles: Iterable[str], excluded: frozenset[str]) -> list[str]:
    """Project roles minus the excluded ones, sorted and without duplicates.

    Excluded roles (the bootstrap deploy roles and the guard's own role) keep
    working, so the account can still be fixed and the switch reset.
    """
    return sorted(set(project_roles) - excluded)


def roles_to_release(project_roles: Iterable[str]) -> list[str]:
    """Every project role, sorted and without duplicates.

    The reset releases excluded roles too: a role excluded today may have been
    denied before it joined the exclusion list.
    """
    return sorted(set(project_roles))
