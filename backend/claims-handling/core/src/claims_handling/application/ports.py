"""What the use cases need from outside, with the errors each port raises."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NewType, Protocol, override

from claims_handling.domain import Conflict, NotFound, Unavailable, UpstreamFailed

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime, timedelta
    from uuid import UUID

    from claims_handling.domain import (
        AdjusterId,
        Claim,
        ClaimId,
        ClaimState,
        Extraction,
        FailedExtraction,
        FieldKey,
        FieldValue,
        NewClaim,
        PiiSpan,
        Reading,
        Receipt,
        Replacement,
        Review,
        ReviewedField,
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


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitedRun:
    """The pipeline run that waited for a Review, if there was one."""

    # Lets its holder end the run, so it is never logged or shown.
    task_token: str | None = field(repr=False)
    waiting_since: datetime | None


class Claims(Protocol):
    """Every stored Claim.

    Each method may also raise ``ClaimsUnavailableError`` (try again in seconds;
    whether a write happened is unknown) or ``ClaimsStoreFailedError``.
    """

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store the Claim, its opener and what they entered, all or nothing.

        Takes the next Claim Number of the UTC year it was opened in. Numbers have
        no gaps: a failed open gives its number back.

        Points it at its Likely Duplicate: the Claim opened first of those with the
        same policy number and date of loss. That one never points back, also when it
        is looked at again later: a Claim that points here is left out.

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

    async def record(
        self, outcome: Extraction | FailedExtraction, *, task_token: str
    ) -> bool:
        """Move Extracting to Awaiting Review with what was read, all or nothing.

        Stores every field, or why there are none, and the token that ends the run
        which now waits for the Review. Fills the Claim's own policy number and date
        of loss where they are blank; what an Adjuster typed stays. Looks for a Likely
        Duplicate again, by what was typed and by what was read.

        Without a Redacted Copy the Claim says that redacting failed; the fields are
        stored all the same.

        Safe to record again: a Claim that awaits the Review of this upload already
        keeps its fields and takes the new token, because each try has its own.

        False, and nothing stored, when the upload is no longer current or its Review
        is over: nobody will ever use the token.
        """
        ...

    async def replace_upload(self, replacement: Replacement) -> tuple[AwaitedRun, ...]:
        """Expect another document, all or nothing: the Claim is Opened until it comes.

        Whatever upload counted before is superseded. It is kept with its fields,
        but nothing of it shows on the Claim any more, its Likely Duplicate included.

        Returns the runs that still wait for a Review of a superseded document. Each
        comes back at every replacement until ``forget_task_token``.

        Raises:
            NotAcceptingUploadsError: the Claim is neither in Opened nor in Awaiting
                Review.
        """
        ...

    async def finish_review(self, review: Review) -> AwaitedRun:
        """Store every decision and move Awaiting Review to Reviewed, all or nothing.

        The reviewed policy number and date of loss become the Claim's own. Returns
        the run to tell; its token stays stored until ``forget_task_token``.

        Raises:
            NotAwaitingReviewError: the Claim isn't in Awaiting Review with that
                upload. Of two Reviews at once, one gets this.
        """
        ...

    async def forget_task_token(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Drop a token that was used. Safe to repeat."""
        ...

    async def reviewed_fields(self, claim_id: ClaimId) -> tuple[ReviewedField, ...]:
        """The decisions of a Claim's Review in the order of the form, if it had one."""
        ...

    async def opened_before(
        self, moment: datetime, *, adjuster: AdjusterId
    ) -> tuple[ClaimId, ...]:
        """All of an Adjuster's Claims opened strictly before ``moment``."""
        ...

    async def unfinished_runs(self, claim_id: ClaimId) -> tuple[str, ...]:
        """The pipeline runs that still work for the Claim.

        The one that reads its document, and those that wait for a Review of any of
        its documents.
        """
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

        Raises:
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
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

    async def newest_version(self, upload: Upload) -> str:
        """Which version whoever names only the upload's key gets now.

        Raises:
            DocumentNotFoundError: there is none.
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


class ExtractedTexts(Protocol):
    """The whole text of each document an extractor has read."""

    async def read_text(self, results_key: str) -> str:
        """Every page in order, with its lines; never empty.

        Raises:
            NotAProofOfLossError: it is some other document.
            UnreadableResultsError: the results are malformed, or have no text.
            ExtractorUnavailableError: try again in seconds.
            ExtractorFailedError: trying again won't help.
        """
        ...


@dataclass(kw_only=True)
class PiiDetectorUnavailableError(Unavailable):
    """The detector is busy, or down for now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class PiiDetectorFailedError(UpstreamFailed):
    """The detector refused the text, or its answer doesn't fit the text."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class PiiDetector(Protocol):
    """Finds personal details in a text. Every call is paid for."""

    async def detect(self, text: str) -> tuple[PiiSpan, ...]:
        """Where they are, in no particular order; they may overlap.

        Dates are among them, policy numbers aren't.

        Raises:
            PiiDetectorUnavailableError: try again in seconds.
            PiiDetectorFailedError: trying again won't help.
        """
        ...


class RedactedCopies(Protocol):
    """The Redacted Copies."""

    async def store(self, upload: Upload, text: str) -> str:
        """Store the upload's one copy and return its key. Again replaces it.

        Raises:
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class DocumentLink:
    """Permission to read one document, for the browser to use without us."""

    url: str = field(repr=False)
    expires_at: datetime


class DocumentLinks(Protocol):
    """Whoever hands out permissions to read a document."""

    async def link(
        self, upload: Upload, *, version_id: str, now: datetime
    ) -> DocumentLink:
        """Allow reading that version of the upload for five minutes.

        Doesn't look whether the document is there.

        Raises:
            DocumentsUnavailableError: try again in seconds.
            DocumentsFailedError: trying again won't help.
        """
        ...


@dataclass(kw_only=True)
class ReviewSignalUnavailableError(Unavailable):
    """The pipeline can't be told now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ReviewSignalFailedError(UpstreamFailed):
    """The pipeline refused the signal: no run waits for that token any more."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} refused the signal"


class ReviewSignals(Protocol):
    """The pipeline runs that wait for a Review."""

    async def reviewed(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Let the run that holds the token go on. A token works once.

        Raises:
            ReviewSignalUnavailableError: try again in seconds.
            ReviewSignalFailedError: trying again won't help.
        """
        ...

    async def superseded(self, claim_id: ClaimId, *, task_token: str) -> None:
        """End the run that holds the token: another document took its place.

        Raises:
            ReviewSignalUnavailableError: try again in seconds.
            ReviewSignalFailedError: trying again won't help.
        """
        ...


@dataclass(kw_only=True)
class PipelineRunsUnavailableError(Unavailable):
    """The pipeline can't stop a run now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class PipelineRunsFailedError(UpstreamFailed):
    """The pipeline refused to stop a run."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class PipelineRuns(Protocol):
    """The runs of the document pipeline, by the name they were received under."""

    async def stop(self, execution_arn: str) -> None:
        """End a run for good, wherever it is. Safe to repeat, and for one long over.

        Raises:
            PipelineRunsUnavailableError: try again in seconds.
            PipelineRunsFailedError: trying again won't help.
        """
        ...


class IngestMetrics(Protocol):
    """What the operators count. Never raises, and never names a Claim."""

    def extraction_failed(self) -> None:
        """A Claim reached Awaiting Review without fields."""
        ...

    def review_waited(self, wait: timedelta) -> None:
        """A Review was submitted, that long after the Claim began to wait for it."""
        ...

    def review_signal_failed(self) -> None:
        """A run waits on: it couldn't be told of a Review or a new document."""
        ...

    def run_superseded(self) -> None:
        """A run that waited for a Review ended, as its document was replaced."""
        ...

    def redaction_failed(self) -> None:
        """A Claim reached Awaiting Review with its fields but no Redacted Copy."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimStateChanged:
    """A Claim reached a state, and whose Claim it is.

    The assignee is in it so that whoever tells them needs no way to read Claims.
    """

    claim_id: ClaimId
    state: ClaimState
    assignee: AdjusterId


@dataclass(kw_only=True)
class ClaimEventsUnavailableError(Unavailable):
    """The event bus can't answer now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ClaimEventsFailedError(UpstreamFailed):
    """The event bus refused an event it should have taken."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} refused the event"


class ClaimEvents(Protocol):
    """Whoever wants to hear that a Claim has changed."""

    async def publish(self, event: ClaimStateChanged) -> None:
        """Tell them. It may arrive twice, late, or after a newer one.

        Raises:
            ClaimEventsUnavailableError: try again in seconds.
            ClaimEventsFailedError: trying again won't help.
        """
        ...


ConnectionId = NewType("ConnectionId", str)


@dataclass(kw_only=True)
class ConnectionsUnavailableError(Unavailable):
    """The list of connections can't be reached now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class ConnectionsFailedError(UpstreamFailed):
    """The list of connections refused a request that should have worked."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} failed"


class Connections(Protocol):
    """Which open pages belong to which Adjuster.

    Each method may also raise ``ConnectionsUnavailableError`` (try again in seconds)
    or ``ConnectionsFailedError``.
    """

    async def add(
        self, connection: ConnectionId, *, adjuster: AdjusterId, expires_at: datetime
    ) -> None:
        """Remember it until about ``expires_at``. Safe to repeat."""
        ...

    async def remove(self, connection: ConnectionId) -> None:
        """Forget it, if it is there."""
        ...

    async def of(self, adjuster: AdjusterId) -> tuple[ConnectionId, ...]:
        """Every connection of theirs; some may be gone, a new one may be missing."""
        ...


@dataclass(kw_only=True)
class SocketsUnavailableError(Unavailable):
    """Messages can't be sent now."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} can't answer now"


@dataclass(kw_only=True)
class SocketsFailedError(UpstreamFailed):
    """A message was refused that should have been sent."""

    @override
    def __str__(self) -> str:
        return f"{self.dependency} refused the message"


class Sockets(Protocol):
    """The open pages themselves."""

    async def send(self, connection: ConnectionId, event: ClaimStateChanged) -> bool:
        """Say that the Claim changed; False when nobody is there any more.

        Raises:
            SocketsUnavailableError: try again in seconds.
            SocketsFailedError: trying again won't help.
        """
        ...


class SocketMetrics(Protocol):
    """What the operators count of the sockets. Never raises, never names a Claim."""

    def send_failed(self) -> None:
        """An open page didn't get its message."""
        ...
