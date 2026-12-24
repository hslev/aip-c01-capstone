"""The ports in memory, for tests of use cases and of entrypoints.

They live here, not among the tests, because every deployable's tests need them. One
contract suite holds each to the same behaviour as the real adapter.
"""

from dataclasses import replace
from datetime import date, timedelta
from typing import TYPE_CHECKING

from claims_handling.application import (
    AwaitedRun,
    ClaimAlreadyOpenedError,
    ClaimNotFoundError,
    ClaimsUnavailableError,
    DocumentLink,
    ReviewSignalFailedError,
)
from claims_handling.domain import (
    FORM_ORDER,
    ClaimNumber,
    ClaimState,
    FailedExtraction,
    FieldKey,
    FieldOrigin,
    FieldValue,
    LikelyDuplicate,
    NotAcceptingUploadsError,
    NotAwaitingReviewError,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping
    from datetime import datetime

    from claims_handling.application import ClaimStateChanged, ConnectionId
    from claims_handling.domain import (
        AdjusterId,
        Claim,
        ClaimId,
        Extraction,
        NewClaim,
        OpeningKey,
        Receipt,
        Replacement,
        Review,
        ReviewedField,
        Upload,
        UploadId,
    )


# Policy number and date of loss: what a Likely Duplicate is found by.
type _Loss = tuple[str | None, date | None]

_REPLACEABLE = frozenset({ClaimState.OPENED, ClaimState.AWAITING_REVIEW})


def _loss_in(values: Iterable[FieldValue]) -> _Loss:
    found = {value.key: value.normalised for value in values}
    day = found.get(FieldKey.DATE_OF_LOSS)
    return (
        found.get(FieldKey.POLICY_NUMBER),
        None if day is None else date.fromisoformat(day),
    )


class InMemoryClaims:
    """Implements ``Claims``, with the ways a database fails its caller.

    ``unavailable`` makes every call fail with it. ``lose_next_answer`` stores the
    next Claim but fails all the same, as when a commit's answer never arrives.
    ``keeps_task_tokens`` fails only when one has to be forgotten.
    """

    def __init__(self, *, unavailable: Exception | None = None) -> None:
        """Start without Claims."""
        self.unavailable = unavailable
        self.lose_next_answer = False
        self.keeps_task_tokens = False
        self._claims: dict[ClaimId, Claim] = {}
        self._opened_by: dict[OpeningKey, ClaimId] = {}
        self._last_number: dict[int, int] = {}
        self._entered: dict[ClaimId, tuple[FieldValue, ...]] = {}
        self._extracted: dict[UploadId, tuple[FieldValue, ...]] = {}
        self._received_by: dict[UploadId, str] = {}
        self._uploads: dict[ClaimId, tuple[UploadId, ...]] = {}
        self._task_tokens: dict[UploadId, str] = {}
        self._waiting_since: dict[UploadId, datetime] = {}
        self._reviewed: dict[ClaimId, tuple[ReviewedField, ...]] = {}
        self._names: dict[AdjusterId, str] = {}
        self._losses: dict[ClaimId, _Loss] = {}
        self._duplicate_of: dict[ClaimId, ClaimId] = {}
        self._acknowledged_at: dict[ClaimId, datetime] = {}

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store the Claim under the next number of its year."""
        self._check_available()
        key = new_claim.opening.key
        if key in self._opened_by:
            return self._with_duplicate(self._claims[self._opened_by[key]])
        if new_claim.id in self._claims:
            raise ClaimAlreadyOpenedError(claim_id=new_claim.id)
        year = new_claim.opening.opened_at.year
        sequence = self._last_number.get(year, 0) + 1
        claim = new_claim.numbered(ClaimNumber(year=year, sequence=sequence))
        self._last_number[year] = sequence
        self._claims[claim.id] = claim
        self._opened_by[key] = claim.id
        self._entered[claim.id] = tuple(
            FieldValue(
                key=entered.key,
                origin=FieldOrigin.FORM,
                raw=entered.raw,
                normalised=entered.normalised,
            )
            for entered in sorted(new_claim.entered, key=lambda e: FORM_ORDER[e.key])
        )
        self._names[claim.assignee] = new_claim.opening.opener.display_name
        self._uploads[claim.id] = (
            () if new_claim.upload_id is None else (new_claim.upload_id,)
        )
        self._losses[claim.id] = _loss_in(self._entered[claim.id])
        self._look_for_duplicate(claim.id, self._losses[claim.id])
        if self.lose_next_answer:
            self.lose_next_answer = False
            raise ClaimsUnavailableError(dependency="memory")
        return self._with_duplicate(claim)

    async def get(self, claim_id: ClaimId) -> Claim:
        """The Claim, whoever it is assigned to."""
        self._check_available()
        try:
            return self._with_duplicate(self._claims[claim_id])
        except KeyError:
            raise ClaimNotFoundError(claim_id=claim_id) from None

    async def assigned_to(
        self, adjuster: AdjusterId, *, before: ClaimId | None, limit: int
    ) -> tuple[Claim, ...]:
        """An Adjuster's Claims by descending id."""
        self._check_available()
        theirs = [
            self._with_duplicate(claim)
            for claim in self._claims.values()
            if claim.assignee == adjuster and (before is None or claim.id < before)
        ]
        return tuple(sorted(theirs, key=lambda c: c.id, reverse=True)[:limit])

    async def field_values(self, claim_id: ClaimId) -> tuple[FieldValue, ...]:
        """The current upload's values, then the typed ones."""
        self._check_available()
        claim = self._claims.get(claim_id)
        if claim is None:
            return ()
        extracted = (
            ()
            if claim.current_upload_id is None
            else self._extracted.get(claim.current_upload_id, ())
        )
        return extracted + self._entered[claim_id]

    async def receive(self, receipt: Receipt) -> bool:
        """Opened becomes Extracting for the first run that asks."""
        self._check_available()
        upload = receipt.upload
        claim = self._claims.get(upload.claim_id)
        if claim is None or claim.current_upload_id != upload.id:
            return False
        if upload.id not in self._received_by and claim.state is ClaimState.OPENED:
            self._received_by[upload.id] = receipt.execution_arn
            self._claims[claim.id] = replace(
                claim, state=ClaimState.EXTRACTING, document_version=receipt.version_id
            )
        return self._received_by.get(upload.id) == receipt.execution_arn

    async def record(
        self, outcome: Extraction | FailedExtraction, *, task_token: str
    ) -> bool:
        """Extracting becomes Awaiting Review, once; the newest token counts."""
        self._check_available()
        upload = outcome.upload
        claim = self._claims.get(upload.claim_id)
        if claim is None or claim.current_upload_id != upload.id:
            return False
        if claim.state is ClaimState.EXTRACTING:
            self._claims[claim.id] = self._extracted_claim(claim, outcome)
        elif claim.state is not ClaimState.AWAITING_REVIEW:
            return False
        self._task_tokens[upload.id] = task_token
        return True

    async def replace_upload(self, replacement: Replacement) -> tuple[AwaitedRun, ...]:
        """Only the new upload counts; the others stay where they are."""
        self._check_available()
        upload = replacement.upload
        claim = self._claims.get(upload.claim_id)
        if claim is None or claim.state not in _REPLACEABLE:
            raise NotAcceptingUploadsError(claim_id=upload.claim_id)
        superseded = self._uploads[claim.id]
        self._uploads[claim.id] = (*superseded, upload.id)
        self._claims[claim.id] = replace(
            claim,
            state=ClaimState.OPENED,
            current_upload_id=upload.id,
            document_version=None,
            policyholder_name=None,
            extraction_failure=None,
            has_redaction_failed=False,
        )
        self._losses[claim.id] = _loss_in(self._entered[claim.id])
        self._look_for_duplicate(claim.id, self._losses[claim.id])
        return tuple(
            self._awaited_run(old) for old in superseded if old in self._task_tokens
        )

    def _with_duplicate(self, claim: Claim) -> Claim:
        if (other_id := self._duplicate_of.get(claim.id)) is None:
            return claim
        other = self._claims[other_id]
        return replace(
            claim,
            likely_duplicate=LikelyDuplicate(
                number=other.number,
                opened_by=self._names[other.assignee],
                acknowledged_at=self._acknowledged_at.get(claim.id),
            ),
        )

    def _look_for_duplicate(self, claim_id: ClaimId, *losses: _Loss) -> None:
        known = {loss for loss in losses if None not in loss}
        matches = [
            other
            for other in self._claims.values()
            if other.id != claim_id
            and self._losses[other.id] in known
            and self._duplicate_of.get(other.id) != claim_id
        ]
        self._duplicate_of.pop(claim_id, None)
        if matches:
            first = min(matches, key=lambda other: (other.opened_at, other.id))
            self._duplicate_of[claim_id] = first.id

    def _awaited_run(self, upload_id: UploadId) -> AwaitedRun:
        return AwaitedRun(
            task_token=self._task_tokens.get(upload_id),
            waiting_since=self._waiting_since.get(upload_id),
        )

    def _extracted_claim(
        self, claim: Claim, outcome: Extraction | FailedExtraction
    ) -> Claim:
        claim = replace(claim, state=ClaimState.AWAITING_REVIEW)
        if isinstance(outcome, FailedExtraction):
            self._waiting_since[outcome.upload.id] = outcome.failed_at
            return replace(claim, extraction_failure=outcome.failure)
        values = tuple(
            FieldValue(
                key=field.key,
                origin=FieldOrigin.EXTRACTION,
                raw=field.raw,
                normalised=field.normalised,
                confidence=field.confidence,
                boxes=field.boxes,
            )
            for field in outcome.fields
        )
        self._waiting_since[outcome.upload.id] = outcome.extracted_at
        self._extracted[outcome.upload.id] = values
        typed, read = self._losses[claim.id], _loss_in(values)
        self._look_for_duplicate(claim.id, typed, read)
        self._losses[claim.id] = (typed[0] or read[0], typed[1] or read[1])
        names = {value.key: value.normalised for value in values}
        return replace(
            claim,
            policyholder_name=names.get(FieldKey.POLICYHOLDER_NAME),
            has_redaction_failed=outcome.redaction is None,
        )

    async def finish_review(self, review: Review) -> AwaitedRun:
        """Awaiting Review becomes Reviewed, once."""
        self._check_available()
        claim = self._claims.get(review.claim_id)
        if (
            claim is None
            or claim.state is not ClaimState.AWAITING_REVIEW
            or claim.current_upload_id != review.upload_id
        ):
            raise NotAwaitingReviewError(claim_id=review.claim_id)
        self._reviewed[claim.id] = review.fields
        self._claims[claim.id] = replace(
            claim,
            state=ClaimState.REVIEWED,
            policyholder_name=review.value_of(FieldKey.POLICYHOLDER_NAME),
        )
        day = review.value_of(FieldKey.DATE_OF_LOSS)
        self._losses[claim.id] = (
            review.value_of(FieldKey.POLICY_NUMBER),
            None if day is None else date.fromisoformat(day),
        )
        if review.is_duplicate_acknowledged:
            self._acknowledged_at[claim.id] = review.reviewed_at
        if review.upload_id is None:
            return AwaitedRun(task_token=None, waiting_since=None)
        return self._awaited_run(review.upload_id)

    async def forget_task_token(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Drop it, unless another one took its place."""
        self._check_available()
        if self.keeps_task_tokens:
            raise ClaimsUnavailableError(dependency="memory")
        for upload_id in self._uploads.get(claim_id, ()):
            if self._task_tokens.get(upload_id) == task_token:
                del self._task_tokens[upload_id]

    async def reviewed_fields(self, claim_id: ClaimId) -> tuple[ReviewedField, ...]:
        """The decisions, as they were stored."""
        self._check_available()
        return self._reviewed.get(claim_id, ())

    def waits_for_signal(self, claim_id: ClaimId) -> bool:
        """Whether a token is still stored, which only a test may ask."""
        return any(upload in self._task_tokens for upload in self._uploads[claim_id])

    async def opened_before(
        self, moment: datetime, *, adjuster: AdjusterId
    ) -> tuple[ClaimId, ...]:
        """Their ids, oldest first."""
        self._check_available()
        return tuple(
            sorted(
                claim.id
                for claim in self._claims.values()
                if claim.assignee == adjuster and claim.opened_at < moment
            )
        )

    async def unfinished_runs(self, claim_id: ClaimId) -> tuple[str, ...]:
        """Who reads the current upload, or received one whose token is still here."""
        self._check_available()
        claim = self._claims.get(claim_id)
        reading = (
            claim.current_upload_id
            if claim is not None and claim.state is ClaimState.EXTRACTING
            else None
        )
        return tuple(
            self._received_by[upload_id]
            for upload_id in self._uploads.get(claim_id, ())
            if upload_id in self._task_tokens or upload_id == reading
        )

    async def remove(
        self, claim_id: ClaimId, *, adjuster: AdjusterId, opened_before: datetime
    ) -> bool:
        """Forget the Claim; its opening key may be used again."""
        self._check_available()
        claim = self._claims.get(claim_id)
        if (
            claim is None
            or claim.assignee != adjuster
            or claim.opened_at >= opened_before
        ):
            return False
        del self._claims[claim_id]
        self._reviewed.pop(claim_id, None)
        self._duplicate_of = {
            later: first
            for later, first in self._duplicate_of.items()
            if claim_id not in {later, first}
        }
        self._opened_by = {
            key: opened for key, opened in self._opened_by.items() if opened != claim_id
        }
        return True

    def _check_available(self) -> None:
        if self.unavailable is not None:
            raise self.unavailable


class InMemoryReviewSignals:
    """Implements ``ReviewSignals`` for runs that wait with the tokens it is given."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        """Fail every signal with ``failure``, if there is one."""
        self.failure = failure
        self.sent: list[tuple[ClaimId, str]] = []
        self.superseded_runs: list[tuple[ClaimId, str]] = []

    async def reviewed(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Remember who was told; a token works once."""
        self._use(task_token)
        self.sent.append((claim_id, task_token))

    async def superseded(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Remember whose run ended; a token works once."""
        self._use(task_token)
        self.superseded_runs.append((claim_id, task_token))

    def _use(self, task_token: str) -> None:
        if self.failure is not None:
            raise self.failure
        if any(used == task_token for _, used in self.sent + self.superseded_runs):
            raise ReviewSignalFailedError(dependency="memory")


class InMemoryPipelineRuns:
    """Implements ``PipelineRuns`` and shows which were stopped."""

    def __init__(self) -> None:
        """Stop whatever is asked, until a test sets ``failure``."""
        self.failure: Exception | None = None
        self.stopped: list[str] = []

    async def stop(self, execution_arn: str) -> None:
        """Remember it."""
        if self.failure is not None:
            raise self.failure
        self.stopped.append(execution_arn)


class InMemoryMetrics:
    """Implements ``IngestMetrics`` and ``SocketMetrics``; shows what was counted."""

    def __init__(self) -> None:
        """Start at nothing."""
        self.failed_extractions = 0
        self.failed_redactions = 0
        self.failed_signals = 0
        self.failed_sends = 0
        self.superseded_runs = 0
        self.review_waits: list[timedelta] = []

    def extraction_failed(self) -> None:
        """Count it."""
        self.failed_extractions += 1

    def review_waited(self, wait: timedelta) -> None:
        """Keep it."""
        self.review_waits.append(wait)

    def review_signal_failed(self) -> None:
        """Count it."""
        self.failed_signals += 1

    def send_failed(self) -> None:
        """Count it."""
        self.failed_sends += 1

    def run_superseded(self) -> None:
        """Count it."""
        self.superseded_runs += 1

    def redaction_failed(self) -> None:
        """Count it."""
        self.failed_redactions += 1


class InMemoryDocumentLinks:
    """Implements ``DocumentLinks`` with addresses nobody can open."""

    async def link(
        self, upload: Upload, *, version_id: str, now: datetime
    ) -> DocumentLink:
        """Name the upload and its version in the address."""
        return DocumentLink(
            url=f"https://intake.invalid/{upload.key}?versionId={version_id}",
            expires_at=now + timedelta(minutes=5),
        )


class InMemoryClaimEvents:
    """Implements ``ClaimEvents`` for nobody but the test."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        """Fail every event with ``failure``, if there is one."""
        self.failure = failure
        self.published: list[ClaimStateChanged] = []

    async def publish(self, event: ClaimStateChanged) -> None:
        """Remember it."""
        if self.failure is not None:
            raise self.failure
        self.published.append(event)


class InMemoryConnections:
    """Implements ``Connections``; ``expiries`` shows when each is forgotten."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        """Start without any; fail every call with ``failure``, if there is one."""
        self.failure = failure
        self.expiries: dict[ConnectionId, datetime] = {}
        self._adjusters: dict[ConnectionId, AdjusterId] = {}

    async def add(
        self, connection: ConnectionId, *, adjuster: AdjusterId, expires_at: datetime
    ) -> None:
        """Remember it."""
        self._check_available()
        self._adjusters[connection] = adjuster
        self.expiries[connection] = expires_at

    async def remove(self, connection: ConnectionId) -> None:
        """Forget it."""
        self._check_available()
        self._adjusters.pop(connection, None)
        self.expiries.pop(connection, None)

    async def of(self, adjuster: AdjusterId) -> tuple[ConnectionId, ...]:
        """In the order they were added."""
        self._check_available()
        return tuple(c for c, whose in self._adjusters.items() if whose == adjuster)

    def _check_available(self) -> None:
        if self.failure is not None:
            raise self.failure


class InMemorySockets:
    """Implements ``Sockets``: those in ``gone`` were closed, ``failures`` break."""

    def __init__(
        self,
        *,
        gone: Collection[ConnectionId] = (),
        failures: Mapping[ConnectionId, Exception] | None = None,
    ) -> None:
        """Everyone else gets their message."""
        self._gone = gone
        self._failures = failures or {}
        self.sent: list[tuple[ConnectionId, ClaimStateChanged]] = []

    async def send(self, connection: ConnectionId, event: ClaimStateChanged) -> bool:
        """Remember who was told what."""
        if connection in self._failures:
            raise self._failures[connection]
        if connection in self._gone:
            return False
        self.sent.append((connection, event))
        return True
