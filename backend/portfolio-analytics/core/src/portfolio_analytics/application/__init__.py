"""Portfolio Analytics use cases.

Skeleton placeholder (#43): later epics replace it with real use cases.
"""

from portfolio_analytics.domain import Region


def region_from_user_input(raw: str) -> Region:
    """Read a Region typed by a staff member, ignoring case and whitespace."""
    return Region(raw.strip().upper())


__all__ = ["region_from_user_input"]
