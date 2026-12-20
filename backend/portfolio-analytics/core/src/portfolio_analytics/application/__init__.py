"""Portfolio Analytics use cases.

Skeleton placeholder (#43): later epics replace it with real use cases.
"""

from dataclasses import dataclass

from portfolio_analytics.domain import Region


@dataclass(frozen=True, slots=True, kw_only=True)
class RegionInput:
    """Command: a Region as a staff member typed it."""

    raw: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RegionRead:
    """The canonical Region."""

    region: Region


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadRegion:
    """Read a typed Region, ignoring case and surrounding whitespace."""

    async def __call__(self, cmd: RegionInput) -> RegionRead:
        """Normalise and validate the typed code."""
        return RegionRead(region=Region(code=cmd.raw.strip().upper()))


__all__ = ["ReadRegion", "RegionInput", "RegionRead"]
