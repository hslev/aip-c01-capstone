"""Portfolio Analytics' error categories (ADR 0003)."""


class PortfolioAnalyticsError(Exception):
    """Category root of Portfolio Analytics errors (ADR 0003); never raised bare."""


class InvalidInput(PortfolioAnalyticsError, ValueError):
    """Category: the caller sent something the context can't accept (API 422)."""


class NotFound(PortfolioAnalyticsError, LookupError):
    """Category: the thing asked for doesn't exist (API 404)."""


class Conflict(PortfolioAnalyticsError):
    """Category: the request contradicts what is already there (API 409)."""


class UpstreamError(PortfolioAnalyticsError):
    """Category: a dependency itself failed."""


class Unavailable(UpstreamError):
    """Category: a dependency failed for now; a retry may work (API 503)."""


class UpstreamFailed(UpstreamError):
    """Category: a dependency failed for good; a retry won't help (API 502)."""


__all__ = [
    "Conflict",
    "InvalidInput",
    "NotFound",
    "PortfolioAnalyticsError",
    "Unavailable",
    "UpstreamError",
    "UpstreamFailed",
]
