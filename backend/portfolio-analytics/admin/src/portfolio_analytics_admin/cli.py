"""``nfip``: fetch, load, bump and sample. Run it as ``mise run nfip:<command>``."""

import argparse
import asyncio
import sys
from typing import TYPE_CHECKING

from portfolio_analytics.application import (
    LoadNfipHistoryCommand,
    PinnedRefresh,
    PortfolioAnalyticsError,
)
from portfolio_analytics_admin.compose import compose
from portfolio_analytics_admin.parquet import write_sample
from portfolio_analytics_admin.pin import NfipPin
from portfolio_analytics_admin.pinned_file import bump, fetch, verify
from portfolio_analytics_admin.settings import Settings

if TYPE_CHECKING:
    from collections.abc import Callable


def _fetch(settings: Settings) -> str:
    pin = NfipPin.read(settings.pin_file)
    what = "downloaded" if fetch(pin, settings.download) else "already have"
    return f"{what} the pinned refresh of {pin.refreshed_on}: {settings.download}"


def _load(settings: Settings) -> str:
    pin = NfipPin.read(settings.pin_file)
    verify(pin, settings.tracked)
    refresh = PinnedRefresh(
        file=settings.tracked, refreshed_on=pin.refreshed_on, md5=pin.md5
    )
    result = asyncio.run(
        compose(settings).load(
            LoadNfipHistoryCommand(refresh=refresh, expected=pin.expected())
        )
    )
    return (
        f"loaded {result.row_count:,} Loss Records over {result.years} years of loss "
        f"(refresh {pin.refreshed_on}); every total matches the pin"
    )


def _bump(settings: Settings) -> str:
    pin = bump(settings.pin_file, settings.download, settings.tracked)
    return (
        f"pinned the refresh of {pin.refreshed_on}: "
        f"{pin.totals.row_count:,} rows, {pin.size_bytes:,} bytes, MD5 {pin.md5}\n"
        "Next: run `mise run nfip:sample`, update DATA_SOURCES.md, commit it all "
        "in one PR, then run `mise run nfip:load`"
    )


def _sample(settings: Settings) -> str:
    verify(NfipPin.read(settings.pin_file), settings.tracked)
    write_sample(settings.tracked, settings.sample)
    return f"wrote {settings.sample}"


_COMMANDS: dict[str, tuple[Callable[[Settings], str], str]] = {
    "fetch": (_fetch, "download FEMA's file; fails if it isn't the pinned refresh"),
    "load": (_load, "load the pinned file into Athena and check its totals"),
    "bump": (_bump, "pin the downloaded refresh and replace the tracked file"),
    "sample": (_sample, "rewrite the committed 1,000-row test sample"),
}


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    """Run one command; print its result, or what went wrong and what to do."""
    parser = argparse.ArgumentParser(prog="nfip", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, summary) in _COMMANDS.items():
        commands.add_parser(name, help=summary)
    command, _ = _COMMANDS[parser.parse_args(argv).command]
    try:
        print(command(settings or Settings()))  # noqa: T201 -- CLI output (expires 2027-12-31)
    except PortfolioAnalyticsError as error:
        print(f"nfip: {error}", file=sys.stderr)  # noqa: T201 -- CLI output (expires 2027-12-31)
        return 1
    return 0


__all__ = ["main"]
