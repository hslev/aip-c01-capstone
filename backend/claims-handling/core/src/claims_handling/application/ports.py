"""What the use cases need from outside, with the errors each port raises."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, override

from claims_handling.domain import Conflict, NotFound, Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime
    from uuid import UUID

    from claims_handling.domain import (
        AdjusterId,
        Claim,
        ClaimId,
        Extraction,
        FieldKey,
        FieldValue,
        NewClaim,
        Reading,
        Receipt,
        Upload,
        UploadId,
    )


class Clock(Protocol):
    """The current moment."""

    def now(self) -> datetime:
        """Now, in UTC."""
        ...


class IdGenerator(Protocol):
    """New identifiers."""

    def new_id(self) -> UUID:
        """A UUIDv7: ids sort by the time they were made."""
        ...


@dataclass(kw_only=True)
class ClaimNotFoundError(NotFound):
    """No such Claim, or it isn't the caller's: the two look the same on purpose."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"no Claim {self.claim_id}"


@dataclass(kw_only=True)
class ClaimAlreadyOpenedError(Conflict):
    """A Claim with this id is already stored."""

    claim_id: ClaimId

    @override
    def __str__(self) -> str:
        return f"Claim {self.claim_id} is already open"


@dataclass(kw_only=True)
class ClaimsUnavailableError(Unavailable):
    """The Claims can't be reached now, for example while the database wakes up."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ClaimsStoreFailedError(UpstreamFailed):
    """The store refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class Claims(Protocol):
    """Every stored Claim.

    Each method may also raise ``ClaimsUnavailableError`` (try again in seconds;
    whether a write happened is unknown) or ``ClaimsStoreFailedError``.
    """

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store the Claim, its opener and what they entered, all or nothing.

        Takes the next Claim Number of the UTC year it was opened in. Numbers have
        no gaps: a failed open gives its number back.

        One Claim per opening key: when a Claim already has it, that Claim is
        returned as it is now and no number is taken, also when two opens race.
        So after ``ClaimsUnavailableError`` it is safe to open again.

        Raises:
            ClaimAlreadyOpenedError: another opening key opened a Claim with this id.
        """
        ...

    async def get(self, claim_id: ClaimId) -> Claim:
        """The Claim, whoever it is assigned to: the caller checks that.

        Raises:
            ClaimNotFoundError: there is none.
        """
        ...

    async def assigned_to(
        self, adjuster: AdjusterId, *, before: ClaimId | None, limit: int
    ) -> tuple[Claim, ...]:
        """Up to ``limit`` of an Adjuster's Claims, newest first, after ``before``."""
        ...

    async def field_values(self, claim_id: ClaimId) -> tuple[FieldValue, ...]:
        """What is known of a Claim's fields; nothing for a Claim that isn't there.

        The values read from the current upload, then those typed in the form, each
        in the order of the form.
        """
        ...

    async def receive(self, receipt: Receipt) -> bool:
        """Take the document in for one pipeline run: Opened becomes Extracting.

        True when the upload is the Claim's current one and this run is the one that
        received it, also when it is told so again. False when another run did, or
        when the upload no longer counts: the run has nothing to do then.
        """
        ...

    async def record(self, extraction: Extraction) -> bool:
        """Store every field and move Extracting to Awaiting Review, all or nothing.

        Fills the Claim's own policy number and date of loss where they are blank;
        what an Adjuster typed stays. False, and nothing stored, unless the upload is
        current and still being extracted, so it is safe to record again.
        """
        ...

    async def opened_before(
        self, moment: datetime, *, adjuster: AdjusterId
    ) -> tuple[ClaimId, ...]:
        """All of an Adjuster's Claims opened strictly before ``moment``."""
        ...

    async def remove(
        self, claim_id: ClaimId, *, adjuster: AdjusterId, opened_before: datetime
    ) -> bool:
        """Delete a Claim with its documents and fields, for good.

        Only if it is that Adjuster's and was opened strictly before the moment.
        False, and nothing deleted, otherwise. Its Claim Number isn't used again.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class UploadGrant:
    """Permission to upload one document, for the browser to use without us."""

    upload_id: UploadId
    url: str
    # The form fields to send before the file, exactly as they are.
    fields: Mapping[str, str]
    expires_at: datetime


class UploadGrants(Protocol):
    """Whoever hands out permissions to upload."""

    async def grant(self, upload: Upload, *, now: datetime) -> UploadGrant:
        """Allow one PDF of at most 10 MB under the upload's own key, for 15 minutes.

        Granting again is harmless: it is the same key.
        """
        ...


@dataclass(kw_only=True)
class DocumentNotFoundError(NotFound):
    """That version of the document is gone."""

    upload_id: UploadId

    @override
    def __str__(self) -> str:
        return f"upload {self.upload_id} isn't stored"


@dataclass(kw_only=True)
class DocumentsUnavailableError(Unavailable):
    """Storage can't answer now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class DocumentsFailedError(UpstreamFailed):
    """Storage refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class Documents(Protocol):
    """The uploaded documents."""

    async def read(self, upload: Upload, *, version_id: str) -> bytes:
        """The bytes of exactly that version, not of a later upload to its key.

        Raises:
            DocumentNotFoundError: it isn't there.
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
        """
        ...


class ClaimFiles(Protocol):
    """Everything stored for a Claim outside its rows."""

    async def delete(self, claim_id: ClaimId) -> None:
        """Delete every version of its documents, extractions and redacted copies.

        Safe to repeat.

        Raises:
            DocumentsUnavailableError: try again in seconds; some may be gone.
            DocumentsFailedError: at least one file is still there.
        """
        ...


@dataclass(kw_only=True)
class StaffUsersUnavailableError(Unavailable):
    """The user directory can't answer now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class StaffUsersFailedError(UpstreamFailed):
    """The user directory refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class StaffUsers(Protocol):
    """The people and machines that can sign in."""

    async def find(self, username: str) -> AdjusterId | None:
        """The id that user's Claims are stored under, or None if there is no such user.

        Raises:
            StaffUsersUnavailableError: try again in seconds.
            StaffUsersFailedError: trying again won't help.
        """
        ...


class PageCounter(Protocol):
    """Whoever can open a PDF."""

    def count(self, pdf: bytes) -> int | None:
        """How many pages it has, or None when it is broken or locked."""
        ...


@dataclass(kw_only=True)
class ExtractorUnavailableError(Unavailable):
    """The extractor is busy, or down for now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ExtractionInterruptedError(Unavailable):
    """The job died of a fault of the extractor's own; a new job may work."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} gave the job up"


@dataclass(kw_only=True)
class ExtractionRefusedError(UpstreamFailed):
    """The extractor won't read this document, however often it is asked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} refused the job"


@dataclass(kw_only=True)
class ExtractorFailedError(UpstreamFailed):
    """The extractor refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


@dataclass(kw_only=True)
class UnreadableResultsError(UpstreamFailed):
    """The results aren't in the shape the extractor documents."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} wrote results nobody can read"


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishedJob:
    """Where a job's results are, and how long it ran when the extractor says so."""

    results_key: str
    seconds: int | None


class Extractor(Protocol):
    """Reads the fields of a document, in a job of its own that takes minutes.

    Each method may also raise ``ExtractorUnavailableError`` (try again in seconds)
    or ``ExtractorFailedError``.
    """

    async def start(self, upload: Upload, *, attempt: int) -> str:
        """Start a job and return its id.

        One job per upload and attempt: starting it again returns the same job, so
        nothing is paid for twice.
        """
        ...

    async def check(self, job_id: str) -> FinishedJob | None:
        """What came of the job, or None while it is running.

        Raises:
            ExtractionInterruptedError: the job died; another attempt may work.
            ExtractionRefusedError: another attempt won't.
        """
        ...

    async def read(self, results_key: str) -> Mapping[FieldKey, Reading]:
        """What the document says, without the fields it doesn't have.

        Raises:
            NotAProofOfLossError: it is some other document.
            UnreadableResultsError: the results are malformed.
        """
        ...
