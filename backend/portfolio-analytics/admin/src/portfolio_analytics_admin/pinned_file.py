"""Keep the local NFIP file and its pin together: fetch, verify and bump.

FEMA serves only the latest refresh, always at the same URL, so a download that
doesn't match the pin normally means FEMA has published a new one.
"""

import hashlib
import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass
from http.client import HTTPException
from typing import TYPE_CHECKING, override

from portfolio_analytics.application import Conflict, NotFound, Unavailable
from portfolio_analytics_admin.parquet import read_totals
from portfolio_analytics_admin.pin import NfipPin, PinnedTotals

if TYPE_CHECKING:
    from pathlib import Path

_CHUNK_BYTES = 1024 * 1024
_TIMEOUT_S = 60
_LFS_POINTER = b"version https://git-lfs.github.com/spec/"
# FEMA's CDN answers 403 to a request without an Accept header.
_HEADERS = {"User-Agent": "nfip-fetch/1.0", "Accept": "*/*"}


@dataclass(kw_only=True)
class NewRefreshError(Conflict):
    """The download is complete but isn't the pinned refresh."""

    md5: str
    pinned_md5: str

    @override
    def __str__(self) -> str:
        """Say what happened and what to run."""
        return (
            f"checksum mismatch: downloaded {self.md5}, pinned {self.pinned_md5}. "
            "FEMA has published a new refresh; run `mise run nfip:bump` to move to it"
        )


@dataclass(kw_only=True)
class DownloadFailedError(Unavailable):
    """The download failed or stopped early."""

    reason: str

    @override
    def __str__(self) -> str:
        """Say how it failed."""
        return f"downloading the NFIP file failed ({self.reason}); try again"


@dataclass(kw_only=True)
class NothingFetchedError(NotFound):
    """There is no download to bump to."""

    file: Path

    @override
    def __str__(self) -> str:
        """Say what to run first."""
        return f"{self.file} doesn't exist; run `mise run nfip:fetch` first"


@dataclass(kw_only=True)
class NotPulledError(NotFound):
    """This clone holds the LFS pointer, or nothing, instead of the file."""

    file: Path

    @override
    def __str__(self) -> str:
        """Say what to run."""
        return f"{self.file} isn't the real file; run `git lfs pull`"


@dataclass(kw_only=True)
class NotThePinnedFileError(Conflict):
    """The tracked file and the committed pin don't belong together."""

    file: Path

    @override
    def __str__(self) -> str:
        """Name the file."""
        return f"{self.file} doesn't have the pinned checksum; restore it or its pin"


def fetch(pin: NfipPin, download: Path) -> bool:
    """Download FEMA's current file; False if the pinned one is already there.

    A new refresh is kept at ``download``, for ``bump`` to pin.

    Raises:
        NewRefreshError: FEMA's file is no longer the pinned refresh.
        DownloadFailedError: FEMA can't be reached, or the file is incomplete.
    """
    if download.is_file() and _md5(download) == pin.md5:
        return False
    download.parent.mkdir(parents=True, exist_ok=True)
    partial = download.with_name(download.name + ".part")
    try:
        _download(str(pin.url), partial)
        partial.replace(download)
    finally:
        partial.unlink(missing_ok=True)
    md5 = _md5(download)
    if md5 != pin.md5:
        raise NewRefreshError(md5=md5, pinned_md5=pin.md5)
    return True


def verify(pin: NfipPin, tracked: Path) -> None:
    """Make sure the tracked file is the real, pinned one.

    Raises:
        NotPulledError: it's missing or still an LFS pointer.
        NotThePinnedFileError: it's another file.
    """
    if not tracked.is_file():
        raise NotPulledError(file=tracked)
    with tracked.open("rb") as file:
        if file.read(len(_LFS_POINTER)) == _LFS_POINTER:
            raise NotPulledError(file=tracked)
    if _md5(tracked) != pin.md5:
        raise NotThePinnedFileError(file=tracked)


def bump(pin_file: Path, download: Path, tracked: Path) -> NfipPin:
    """Pin the downloaded refresh and make it the tracked file.

    Raises:
        NothingFetchedError: there is no download.
        NotAnNfipFileError: the download can't be read; nothing is changed.
    """
    if not download.is_file():
        raise NothingFetchedError(file=download)
    totals = PinnedTotals.model_validate(read_totals(download), from_attributes=True)
    pin = NfipPin(
        url=NfipPin.read(pin_file).url,
        # FEMA stamps every row with the date of the refresh.
        refreshed_on=totals.as_of_max.date(),
        md5=_md5(download),
        size_bytes=download.stat().st_size,
        totals=totals,
    )
    tracked.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(download, tracked)
    pin.write(pin_file)
    return pin


def _download(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers=_HEADERS)  # noqa: S310 -- the URL is the committed pin's, validated as http(s) (expires 2027-12-31)
    try:
        with (
            urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response,  # noqa: S310 -- as above (expires 2027-12-31)
            target.open("wb") as file,
        ):
            shutil.copyfileobj(response, file, _CHUNK_BYTES)
            announced = response.headers.get("Content-Length")
    except urllib.error.HTTPError as exc:
        exc.close()  # it still holds the open response
        raise DownloadFailedError(reason=f"HTTP {exc.code}") from exc
    except (OSError, HTTPException) as exc:
        raise DownloadFailedError(reason=type(exc).__name__) from exc
    # Reading in chunks, http.client doesn't complain when the server hangs up.
    if announced is not None and target.stat().st_size != int(announced):
        raise DownloadFailedError(reason="incomplete file")


def _md5(file: Path) -> str:
    # FEMA's CDN publishes an MD5, so that is what we pin; it guards against
    # mix-ups, not attackers.
    with file.open("rb") as content:
        return hashlib.file_digest(
            content, lambda: hashlib.md5(usedforsecurity=False)
        ).hexdigest()


__all__ = [
    "DownloadFailedError",
    "NewRefreshError",
    "NotPulledError",
    "NotThePinnedFileError",
    "NothingFetchedError",
    "bump",
    "fetch",
    "verify",
]
