"""Keep the local NFIP file and its pin together: fetch, verify and bump.

FEMA serves only the latest refresh, always at the same URL. Once it moves on,
the snapshot that `load` archived in S3 is the only source of the pinned one.
The file reaches its final path only after its checksum was verified.
"""

import hashlib
import shutil
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from http.client import HTTPException
from typing import TYPE_CHECKING, Literal, override

from portfolio_analytics.application import (
    Conflict,
    DependencyFailedError,
    DependencyUnavailableError,
    NotFound,
    SnapshotConflictError,
    SnapshotMissingError,
    Unavailable,
)
from portfolio_analytics_admin.parquet import read_totals
from portfolio_analytics_admin.pin import NfipPin, PinnedTotals

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from datetime import date
    from pathlib import Path

    # Writes the archived file of a refresh to a path, or raises a port error.
    type Restore = Callable[[date, Path], None]

_CHUNK_BYTES = 1024 * 1024
_TIMEOUT_S = 60
# FEMA's CDN answers 403 to a request without an Accept header.
_HEADERS = {"User-Agent": "nfip-fetch/1.0", "Accept": "*/*"}


@dataclass(kw_only=True)
class NewRefreshError(Conflict):
    """FEMA served a complete file that isn't the pinned refresh."""

    sha256: str

    @override
    def __str__(self) -> str:
        """Say what happened."""
        return (
            "FEMA no longer serves the pinned refresh "
            f"(its file now has SHA-256 {self.sha256})"
        )


@dataclass(kw_only=True)
class DownloadFailedError(Unavailable):
    """The download from FEMA failed or stopped early."""

    reason: str

    @override
    def __str__(self) -> str:
        """Say how it failed."""
        return f"downloading the NFIP file from FEMA failed ({self.reason})"


@dataclass(kw_only=True)
class NoSourceError(Unavailable):
    """Neither FEMA nor the S3 snapshot could give us the pinned file."""

    file: Path
    fema: NewRefreshError | DownloadFailedError
    snapshot: (
        SnapshotMissingError
        | SnapshotConflictError
        | DependencyFailedError
        | DependencyUnavailableError
    )

    @override
    def __str__(self) -> str:
        """Say why each source failed, and what to do about it."""
        copy = f"copy the pinned file to {self.file} from someone who has it"
        if isinstance(
            self.snapshot, (DependencyFailedError, DependencyUnavailableError)
        ):
            advice = (
                "The snapshot needs AWS access: run `aws sso login`, export "
                "AWS_PROFILE and run `mise run nfip:fetch` again"
            )
        elif isinstance(self.fema, NewRefreshError):
            advice = (
                f"Either {copy}, or run `mise run nfip:bump` to move the pin to "
                "FEMA's current refresh"
            )
        else:
            advice = f"Run `mise run nfip:fetch` again later, or {copy}"
        return f"{self.fema}, and the fallback failed: {self.snapshot}. {advice}"


@dataclass(kw_only=True)
class NotFetchedError(NotFound):
    """This clone doesn't have the file yet."""

    file: Path

    @override
    def __str__(self) -> str:
        """Say what to run."""
        return f"{self.file} doesn't exist; run `mise run nfip:fetch` first"


@dataclass(kw_only=True)
class NotThePinnedFileError(Conflict):
    """The local file isn't the one the committed pin names."""

    file: Path

    @override
    def __str__(self) -> str:
        """Say what to run."""
        return (
            f"{self.file} doesn't have the pinned checksum; "
            "run `mise run nfip:fetch` to replace it"
        )


def fetch(pin: NfipPin, file: Path, restore: Restore) -> str:
    """Put the pinned refresh at ``file``, and say how it got there.

    ``restore`` is called only if FEMA can't give us the pinned bytes.

    Raises:
        NoSourceError: neither source could; what was at ``file`` is still there.
    """
    if file.is_file() and _digest(file, "sha256") == pin.sha256:
        return "already there"
    with _scratch(file) as partial:
        try:
            _download(str(pin.url), partial)
            if (found := _digest(partial, "sha256")) != pin.sha256:
                raise NewRefreshError(sha256=found)  # noqa: TRY301 -- both FEMA failures take the same fallback (expires 2027-12-31)
            how = "downloaded from FEMA"
        except (NewRefreshError, DownloadFailedError) as fema:
            _restore(pin, partial, restore, file=file, fema=fema)
            how = f"restored from the S3 snapshot, because {fema}"
        partial.replace(file)
    return how


def verify(pin: NfipPin, file: Path) -> None:
    """Make sure the local file is the pinned one.

    Raises:
        NotFetchedError: it's missing.
        NotThePinnedFileError: it's another file.
    """
    if not file.is_file():
        raise NotFetchedError(file=file)
    if _digest(file, "sha256") != pin.sha256:
        raise NotThePinnedFileError(file=file)


def bump(pin_file: Path, file: Path) -> NfipPin:
    """Download FEMA's current refresh, pin it and make it the local file.

    A failure changes nothing.

    Raises:
        DownloadFailedError: FEMA can't be reached, or the file is incomplete.
        NotAnNfipFileError: what FEMA served can't be read.
    """
    url = NfipPin.read(pin_file).url
    with _scratch(file) as partial:
        _download(str(url), partial)
        totals = PinnedTotals.model_validate(read_totals(partial), from_attributes=True)
        pin = NfipPin(
            url=url,
            # FEMA stamps every row with the date of the refresh.
            refreshed_on=totals.as_of_max.date(),
            sha256=_digest(partial, "sha256"),
            md5=_digest(partial, "md5"),
            size_bytes=partial.stat().st_size,
            totals=totals,
        )
        pin.write(pin_file)
        partial.replace(file)
    return pin


def _restore(
    pin: NfipPin,
    partial: Path,
    restore: Restore,
    *,
    file: Path,
    fema: NewRefreshError | DownloadFailedError,
) -> None:
    try:
        restore(pin.refreshed_on, partial)
        if _digest(partial, "sha256") != pin.sha256:
            raise SnapshotConflictError(refreshed_on=pin.refreshed_on)  # noqa: TRY301 -- reported like the archive's own failures (expires 2027-12-31)
    except (
        SnapshotMissingError,
        SnapshotConflictError,
        DependencyFailedError,
        DependencyUnavailableError,
    ) as snapshot:
        raise NoSourceError(file=file, fema=fema, snapshot=snapshot) from snapshot


@contextmanager
def _scratch(file: Path) -> Generator[Path]:
    """Yield a path beside ``file`` that is gone afterwards, unless it was moved."""
    file.parent.mkdir(parents=True, exist_ok=True)
    partial = file.with_name(file.name + ".part")
    try:
        yield partial
    finally:
        partial.unlink(missing_ok=True)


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


def _digest(file: Path, algorithm: Literal["sha256", "md5"]) -> str:
    with file.open("rb") as content:
        return hashlib.file_digest(
            content, lambda: hashlib.new(algorithm, usedforsecurity=False)
        ).hexdigest()


__all__ = [
    "DownloadFailedError",
    "NewRefreshError",
    "NoSourceError",
    "NotFetchedError",
    "NotThePinnedFileError",
    "bump",
    "fetch",
    "verify",
]
