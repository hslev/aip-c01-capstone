"""Send the documents through the deployed system, and record its answers."""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Protocol

from evals.recording import CaseRecording, Submission, record_case, start_recording
from evals.review import review_to_truth

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping
    from pathlib import Path
    from uuid import UUID

    from contracts.claims_handling.api import (
        ClaimDetail,
        OpenedClaim,
        SubmitReviewRequest,
        UploadGrant,
    )
    from evals.golden_set import GoldenCase
    from evals.recording import RunInfo

_AT_ONCE = 4
_POLL_S = 5
_CASE_S = 600
# The workflow stops its job after an hour, and a run without a score says nothing.
_RUN_S = 2700


class RefusedError(Exception):
    """The run would be useless or too dear, so nothing was asked of AWS."""


class SiteError(Exception):
    """The deployed system answered something no case can go on from."""


class SiteBusyError(SiteError):
    """It may answer the same request in a while: Aurora wakes, or it is throttled."""


class CaseTimeoutError(Exception):
    """A case took longer than it may; the message is what it waited for."""


class Site(Protocol):
    """The deployed system, as the evals user sees it.

    Every method raises SiteError, or SiteBusyError when trying again may help.
    """

    def sweep(self) -> int:
        """Remove every Claim of the evals user; returns how many there were."""
        ...

    def open_claim(self, idempotency_key: str) -> OpenedClaim:
        """Open a Claim by upload, or get the one this key opened."""
        ...

    def upload(self, grant: UploadGrant, content: bytes) -> None:
        """Send the document."""
        ...

    def claim(self, claim_id: UUID) -> ClaimDetail:
        """The Claim as it is now."""
        ...

    def submit_review(self, claim_id: UUID, review: SubmitReviewRequest) -> Submission:
        """Submit the Review; a refusal is an answer, not an error."""
        ...

    def redacted_copy(self, claim_id: UUID, upload_id: UUID) -> str | None:
        """The Redacted Copy's text, or None when there is none."""
        ...


class Timer(Protocol):
    """Time, so that tests don't have to wait."""

    def monotonic(self) -> float:
        """Seconds since some moment."""
        ...

    def sleep(self, seconds: float, /) -> None:
        """Wait."""
        ...


class RealTimer:
    """The machine's own time."""

    def monotonic(self) -> float:
        """Seconds since some moment."""
        return time.monotonic()

    def sleep(self, seconds: float, /) -> None:
        """Wait."""
        time.sleep(seconds)


@dataclass(frozen=True, slots=True, kw_only=True)
class Collector:
    """Records one run, four documents at a time."""

    site: Site
    timer: Timer
    # Shows progress.
    tell: Callable[[str], None]

    def collect(
        self,
        folder: Path,
        info: RunInfo,
        cases: Iterable[GoldenCase],
        documents: Mapping[str, bytes],
    ) -> None:
        """Sweep, then take every case to its Review.

        A Likely Duplicate names the earliest Claim with the same loss. So Claims of
        earlier runs go first, and a duplicate is opened only once its first document
        has been read.

        After 45 minutes whatever isn't finished counts as timed out, so that a run
        in which nothing works still ends with a score.

        Raises:
            SiteError: the sweep failed. A case that fails is recorded instead.
        """
        run_deadline = self.timer.monotonic() + _RUN_S
        self.tell(f"removed {self.site.sweep()} Claims of earlier runs")
        start_recording(folder, info)
        cases = tuple(cases)
        waves = (
            [case for case in cases if case.duplicate_of is None],
            [case for case in cases if case.duplicate_of is not None],
        )

        def record(case: GoldenCase) -> None:
            key = f"{info.run_id}:{case.id}"
            recording = self._case(key, case, documents[case.id], run_deadline)
            record_case(folder, recording)
            self.tell(f"{case.id}: {recording.unfinished or 'recorded'}")

        with ThreadPoolExecutor(max_workers=_AT_ONCE) as pool:
            for wave in waves:
                # The list waits for the whole wave, and raises what went wrong.
                list(pool.map(record, wave))

    def _case(
        self, key: str, case: GoldenCase, document: bytes, run_deadline: float
    ) -> CaseRecording:
        now = self.timer.monotonic()
        if now + _POLL_S > run_deadline:
            message = (
                f"timed out with the run after {_RUN_S // 60} minutes; not started"
            )
            return CaseRecording(case_id=case.id, unfinished=message)
        deadline = min(now + _CASE_S, run_deadline)
        try:
            return self._go_through(key, case, document, deadline)
        except CaseTimeoutError as error:
            limit = (
                f"after {_CASE_S // 60} minutes"
                if deadline < run_deadline
                else f"with the run after {_RUN_S // 60} minutes"
            )
            return CaseRecording(
                case_id=case.id, unfinished=f"timed out {limit}; last: {error}"
            )
        except SiteError as error:
            return CaseRecording(case_id=case.id, unfinished=str(error))

    def _go_through(
        self, key: str, case: GoldenCase, document: bytes, deadline: float
    ) -> CaseRecording:
        opened = self._patiently(lambda: self.site.open_claim(key), deadline)
        grant = opened.upload
        if grant is None:
            message = "the Claim was opened without permission to upload"
            raise SiteError(message)
        self._patiently(lambda: self.site.upload(grant, document), deadline)
        detail = self._wait_for_review(opened.claim_id, deadline)
        copy = self._patiently(
            lambda: self.site.redacted_copy(opened.claim_id, grant.upload_id), deadline
        )
        return CaseRecording(
            case_id=case.id,
            # The link is a key to the document, and dead in a few minutes.
            detail=detail.model_copy(update={"document": None}),
            submission=self._submit(case, detail, deadline),
            redacted_copy=copy,
        )

    def _wait_for_review(self, claim_id: UUID, deadline: float) -> ClaimDetail:
        while True:
            detail = self._patiently(lambda: self.site.claim(claim_id), deadline)
            if detail.state == "awaiting_review":
                return detail
            self._pause(deadline, waiting_for=f"the Claim, which is {detail.state}")

    def _submit(
        self, case: GoldenCase, detail: ClaimDetail, deadline: float
    ) -> Submission:
        review = review_to_truth(case, detail)
        claim_id = detail.claim_id
        answer = self._patiently(
            lambda: self.site.submit_review(claim_id, review), deadline
        )
        if answer.status != HTTPStatus.CONFLICT:
            return answer
        # The first try may have got through although its answer didn't.
        now = self._patiently(lambda: self.site.claim(claim_id), deadline)
        if now.state == "reviewed":
            return Submission(status=HTTPStatus.OK, state=now.state)
        return answer

    def _patiently[Answer](self, ask: Callable[[], Answer], deadline: float) -> Answer:
        while True:
            try:
                return ask()
            except SiteBusyError as busy:
                self._pause(deadline, waiting_for=str(busy))

    def _pause(self, deadline: float, *, waiting_for: str) -> None:
        if self.timer.monotonic() + _POLL_S > deadline:
            raise CaseTimeoutError(waiting_for)
        self.timer.sleep(_POLL_S)
