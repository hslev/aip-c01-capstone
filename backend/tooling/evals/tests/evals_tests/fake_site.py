"""The deployed system in memory: it reads every document perfectly."""

import threading
from typing import TYPE_CHECKING

from contracts.claims_handling.api import DocumentLink, OpenedClaim, UploadGrant
from evals.collect import SiteBusyError

from .recorded_run import (
    NOW,
    case_of,
    perfect_case,
    perfect_detail,
    perfect_submission,
)

if TYPE_CHECKING:
    from collections.abc import Collection
    from uuid import UUID

    from contracts.claims_handling.api import ClaimDetail, SubmitReviewRequest
    from evals.recording import Submission


class FakeTimer:
    """Time that passes only when somebody waits."""

    def __init__(self) -> None:
        """Start at zero."""
        self._now = 0.0
        self._lock = threading.Lock()

    def monotonic(self) -> float:
        """Seconds slept so far, by anybody."""
        with self._lock:
            return self._now

    def sleep(self, seconds: float, /) -> None:
        """Let time pass at once."""
        with self._lock:
            self._now += seconds


class FakeSite:
    """Remembers what happened in which order."""

    def __init__(
        self, *, stuck: Collection[str] = (), at_once: int | None = None
    ) -> None:
        """Set what goes wrong.

        Args:
            stuck: the cases that never leave Extracting.
            at_once: how many uploads wait for each other before any goes on.
        """
        self.events: list[str] = []
        self.keys: list[str] = []
        self.busy = 0
        self.reviews: dict[str, SubmitReviewRequest] = {}
        self.is_answer_lost = False
        self._stuck = stuck
        self._together = (
            None if at_once is None else threading.Barrier(at_once, timeout=0.5)
        )
        self._cases: dict[UUID, str] = {}
        self._lock = threading.Lock()

    def sweep(self) -> int:
        """Three Claims were left."""
        self.events.append("sweep")
        return 3

    def open_claim(self, idempotency_key: str) -> OpenedClaim:
        """Open the Claim of the case that the key names, unless busy."""
        case_id = idempotency_key.rpartition(":")[2]
        with self._lock:
            self.keys.append(idempotency_key)
            if self.busy:
                self.busy -= 1
                message = "the API answered 503"
                raise SiteBusyError(message)
            detail = perfect_detail(case_of(case_id))
            self._cases[detail.claim_id] = case_id
            self.events.append(f"open {case_id}")
        assert detail.upload_id is not None
        return OpenedClaim(
            **detail.model_dump(include=set(OpenedClaim.model_fields) - {"upload"}),
            upload=UploadGrant(
                upload_id=detail.upload_id,
                url="https://bucket",
                fields={},
                expires_at=NOW,
            ),
        )

    def upload(self, grant: UploadGrant, content: bytes) -> None:
        """Take the document."""
        assert content == b"%PDF of " + self._case_of_upload(grant).encode()
        if self._together is not None:
            self._together.wait()

    def claim(self, claim_id: UUID) -> ClaimDetail:
        """Awaiting Review, or Reviewed once a Review was taken."""
        case_id = self._cases[claim_id]
        state = "extracting" if case_id in self._stuck else "awaiting_review"
        if case_id in self.reviews:
            state = "reviewed"
        with self._lock:
            self.events.append(f"read {case_id}")
        link = DocumentLink(url="https://bucket/secret", expires_at=NOW)
        return perfect_detail(case_of(case_id)).model_copy(
            update={"state": state, "document": link}
        )

    def submit_review(self, claim_id: UUID, review: SubmitReviewRequest) -> Submission:
        """Answer as the API's contract says."""
        case_id = self._cases[claim_id]
        answer = perfect_submission(case_of(case_id))
        if case_id in self.reviews:
            return answer.model_copy(update={"status": 409, "state": None})
        self.reviews[case_id] = review
        if self.is_answer_lost:
            message = "the API can't be reached"
            raise SiteBusyError(message)
        return answer

    def redacted_copy(self, claim_id: UUID, upload_id: UUID) -> str | None:
        """Without any personal detail."""
        case = case_of(self._cases[claim_id])
        assert upload_id == perfect_detail(case).upload_id
        return perfect_case(case).redacted_copy

    def _case_of_upload(self, grant: UploadGrant) -> str:
        return next(
            case_id
            # A copy: other cases open their Claims on their own threads meanwhile.
            for case_id in list(self._cases.values())
            if perfect_detail(case_of(case_id)).upload_id == grant.upload_id
        )
