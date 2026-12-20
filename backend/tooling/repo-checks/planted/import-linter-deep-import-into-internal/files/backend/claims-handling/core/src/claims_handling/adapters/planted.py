"""Planted: an adapter deep-importing another package's _internal/."""

from capstone_platform._internal.clock import SECONDS_PER_DAY

__all__ = ["SECONDS_PER_DAY"]
