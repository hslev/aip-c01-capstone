"""The running release, for OpenTelemetry's ``service.version`` (#75)."""

from importlib.metadata import version


def service_version(distribution: str) -> str:
    """The installed version of ``distribution``, e.g. ``"cost-guard"``.

    Every workspace package carries the repo version from the root ``VERSION``
    file (``mise run release`` keeps them in lockstep), and each Lambda zip
    installs its packages' ``dist-info``, so this is the release that's
    deployed. The tracing setup sets it as the ``service.version`` resource
    attribute. No git SHA: stamping one in would change every zip's hash on
    every merge.

    Raises:
        importlib.metadata.PackageNotFoundError: ``distribution`` isn't
            installed, so a typo fails the cold start instead of
            reporting a made-up version.
    """
    return version(distribution)
