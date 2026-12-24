"""Adjuster: the staff member who works the Claims assigned to them."""

from dataclasses import dataclass
from typing import NewType

# An Adjuster's permanent id: the `sub` of their Cognito user.
AdjusterId = NewType("AdjusterId", str)


@dataclass(frozen=True, slots=True, kw_only=True)
class Adjuster:
    """The Adjuster acting: who they are, and the name other staff know them by."""

    id: AdjusterId
    display_name: str
