"""The ``Claims`` port over the Data API.

One long module, because it is one adapter: its methods share the queries, the
translation of errors and the mapping of rows.
"""

from contextlib import contextmanager
from dataclasses import asdict
from datetime import date
from typing import TYPE_CHECKING

from capstone_platform.data_api import (
    DataApiError,
    DatabaseResumingError,
    DatabaseUnavailableError,
    Json,
    UniqueViolationError,
)
from claims_handling.application import (
    AwaitedRun,
    ClaimAlreadyOpenedError,
    ClaimNotFoundError,
    ClaimsStoreFailedError,
    ClaimsUnavailableError,
)
from claims_handling.domain import (
    FORM_ORDER,
    AdjusterId,
    Box,
    Claim,
    ClaimId,
    ClaimNumber,
    ClaimState,
    Decision,
    ExtractionFailure,
    FailedExtraction,
    FieldKey,
    FieldOrigin,
    FieldValue,
    LikelyDuplicate,
    NotAcceptingUploadsError,
    NotAwaitingReviewError,
    OpenedVia,
    ReviewedField,
    Upload,
    UploadId,
    ValueOrigin,
    failure_named,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping
    from datetime import datetime

    from capstone_platform.data_api import DataApi, Row, SqlExecutor, SqlValue
    from claims_handling.domain import (
        Extraction,
        NewClaim,
        Receipt,
        Replacement,
        Review,
    )

_DEPENDENCY = "aurora"


class PostgresClaims:
    """Implements ``Claims`` with the named queries of ``queries/claims.sql``."""

    def __init__(self, *, database: DataApi, queries: Mapping[str, str]) -> None:
        """Take the client and the queries, both built once per cold start."""
        self._database = database
        self._queries = queries

    async def open(self, new_claim: NewClaim) -> Claim:
        """Store everything in one transaction, the Claim Number included.

        A repeat breaks the unique opening key, so its transaction rolls back and
        gives the number back; only then is the first Claim read.
        """
        with _translated():
            try:
                async with self._database.transaction() as transaction:
                    return await self._store(transaction, new_claim)
            except UniqueViolationError as error:
                rows = await self._run(
                    self._database,
                    "find_claim_id_by_opening_key",
                    opening_key=new_claim.opening.key.value,
                )
                if not rows:
                    raise ClaimAlreadyOpenedError(claim_id=new_claim.id) from error
        return await self.get(ClaimId(rows[0]["id"]))

    async def get(self, claim_id: ClaimId) -> Claim:
        """The Claim, whoever it is assigned to."""
        with _translated():
            rows = await self._run(self._database, "find_claim", id=claim_id)
        if not rows:
            raise ClaimNotFoundError(claim_id=claim_id)
        return _to_claim(rows[0])

    async def assigned_to(
        self, adjuster: AdjusterId, *, before: ClaimId | None, limit: int
    ) -> tuple[Claim, ...]:
        """An Adjuster's Claims by descending id."""
        with _translated():
            rows = await self._run(
                self._database,
                "list_assigned_claims",
                assignee_sub=adjuster,
                before=before,
                limit=limit,
            )
        return tuple(_to_claim(row) for row in rows)

    async def field_values(self, claim_id: ClaimId) -> tuple[FieldValue, ...]:
        """The current upload's values, then the typed ones."""
        with _translated():
            rows = await self._run(
                self._database, "list_field_values", claim_id=claim_id
            )
        return tuple(
            sorted(
                map(_to_field_value, rows),
                key=lambda v: (v.origin is FieldOrigin.FORM, FORM_ORDER[v.key]),
            )
        )

    async def receive(self, receipt: Receipt) -> bool:
        """Take it if nobody did, else see whether it was this very run."""
        upload = receipt.upload
        with _translated():
            taken = await self._run(
                self._database,
                "receive_upload",
                claim_id=upload.claim_id,
                upload_id=upload.id,
                version_id=receipt.version_id,
                etag=receipt.etag,
                execution_arn=receipt.execution_arn,
                at=receipt.received_at,
            )
            if not taken:
                taken = await self._run(
                    self._database,
                    "find_received_upload",
                    claim_id=upload.claim_id,
                    upload_id=upload.id,
                    execution_arn=receipt.execution_arn,
                )
        return bool(taken)

    async def record(
        self, outcome: Extraction | FailedExtraction, *, task_token: str
    ) -> bool:
        """Lock the losses, then store: of two at once, the second sees the first."""
        upload, params = outcome.upload, _to_params(outcome)
        with _translated():
            async with self._database.transaction() as transaction:
                await self._run(
                    transaction,
                    "lock_losses",
                    claim_id=upload.claim_id,
                    policy_number=params["policy_number"],
                    date_of_loss=params["date_of_loss"],
                )
                waits = await self._run(
                    transaction,
                    "record_extraction",
                    claim_id=upload.claim_id,
                    upload_id=upload.id,
                    task_token=task_token,
                    **params,
                )
                if not waits:
                    waits = await self._run(
                        transaction,
                        "replace_task_token",
                        claim_id=upload.claim_id,
                        upload_id=upload.id,
                        task_token=task_token,
                    )
        return bool(waits)

    async def replace_upload(self, replacement: Replacement) -> tuple[AwaitedRun, ...]:
        """Lock its loss and the Claim, then write: of two, the second sees all.

        The loss first, as ``record`` does, or the two could wait for each other.
        """
        upload, at = replacement.upload, replacement.at
        with _translated():
            async with self._database.transaction() as transaction:
                await self._run(
                    transaction,
                    "lock_losses",
                    claim_id=upload.claim_id,
                    policy_number=None,
                    date_of_loss=None,
                )
                if not await self._run(
                    transaction, "lock_replaceable_claim", claim_id=upload.claim_id
                ):
                    raise NotAcceptingUploadsError(claim_id=upload.claim_id)
                waiting = await self._run(
                    transaction,
                    "supersede_uploads",
                    claim_id=upload.claim_id,
                    at=at,
                )
                await self._insert_upload(transaction, upload, at=at)
                await self._run(
                    transaction, "reopen_claim", claim_id=upload.claim_id, at=at
                )
        return tuple(_to_awaited_run(row) for row in waiting if row["task_token"])

    async def finish_review(self, review: Review) -> AwaitedRun:
        """One statement, so the decisions and the new state commit together."""
        rows = [
            {
                "field_key": field.key.value,
                "decision": field.decision.value,
                "value": field.value,
                "value_origin": field.origin.value,
            }
            for field in review.fields
        ]
        day = review.value_of(FieldKey.DATE_OF_LOSS)
        with _translated():
            finished = await self._run(
                self._database,
                "finish_review",
                claim_id=review.claim_id,
                upload_id=review.upload_id,
                decisions=Json(value=rows),
                policy_number=review.value_of(FieldKey.POLICY_NUMBER),
                date_of_loss=None if day is None else date.fromisoformat(day),
                is_duplicate_acknowledged=review.is_duplicate_acknowledged,
                at=review.reviewed_at,
            )
        if not finished:
            raise NotAwaitingReviewError(claim_id=review.claim_id)
        return _to_awaited_run(finished[0])

    async def forget_task_token(self, claim_id: ClaimId, *, task_token: str) -> None:
        """Clear it wherever the Claim's documents still hold it."""
        with _translated():
            await self._run(
                self._database,
                "forget_task_token",
                claim_id=claim_id,
                task_token=task_token,
            )

    async def reviewed_fields(self, claim_id: ClaimId) -> tuple[ReviewedField, ...]:
        """The decisions, sorted like the form."""
        with _translated():
            rows = await self._run(
                self._database, "list_review_decisions", claim_id=claim_id
            )
        return tuple(
            sorted(map(_to_reviewed_field, rows), key=lambda f: FORM_ORDER[f.key])
        )

    async def opened_before(
        self, moment: datetime, *, adjuster: AdjusterId
    ) -> tuple[ClaimId, ...]:
        """Their ids, oldest first."""
        with _translated():
            rows = await self._run(
                self._database,
                "list_claims_opened_before",
                assignee_sub=adjuster,
                moment=moment,
            )
        return tuple(ClaimId(row["id"]) for row in rows)

    async def unfinished_runs(self, claim_id: ClaimId) -> tuple[str, ...]:
        """Those whose document is being read, or still has a token."""
        with _translated():
            rows = await self._run(
                self._database, "list_unfinished_runs", claim_id=claim_id
            )
        return tuple(str(row["execution_arn"]) for row in rows)

    async def remove(
        self, claim_id: ClaimId, *, adjuster: AdjusterId, opened_before: datetime
    ) -> bool:
        """One statement: the schema deletes what belongs to the Claim."""
        with _translated():
            removed = await self._run(
                self._database,
                "delete_claim_opened_before",
                id=claim_id,
                assignee_sub=adjuster,
                moment=opened_before,
            )
        return bool(removed)

    async def _store(self, transaction: SqlExecutor, new_claim: NewClaim) -> Claim:
        opener, at = new_claim.opening.opener, new_claim.opening.opened_at
        await self._run(
            transaction,
            "upsert_adjuster",
            sub=opener.id,
            display_name=opener.display_name,
            at=at,
        )
        (counter,) = await self._run(transaction, "next_claim_number", year=at.year)
        claim = new_claim.numbered(
            ClaimNumber(year=at.year, sequence=counter["last_value"])
        )
        policy_number = (
            None if new_claim.policy_number is None else new_claim.policy_number.value
        )
        await self._run(
            transaction,
            "lock_losses",
            claim_id=claim.id,
            policy_number=policy_number,
            date_of_loss=new_claim.date_of_loss,
        )
        await self._run(
            transaction,
            "insert_claim",
            id=claim.id,
            claim_number=str(claim.number),
            state=claim.state.value,
            opened_via=claim.opened_via.value,
            opening_key=new_claim.opening.key.value,
            assignee_sub=claim.assignee,
            policy_number=policy_number,
            date_of_loss=new_claim.date_of_loss,
            opened_at=at,
        )
        for entered in new_claim.entered:
            await self._run(
                transaction,
                "insert_entered_value",
                claim_id=claim.id,
                field_key=entered.key.value,
                raw=entered.raw,
                normalised=entered.normalised,
            )
        if new_claim.upload_id is not None:
            upload = Upload(claim_id=claim.id, id=new_claim.upload_id)
            await self._insert_upload(transaction, upload, at=at)
        # Read back, because storing it is what found its Likely Duplicate.
        (stored,) = await self._run(transaction, "find_claim", id=claim.id)
        return _to_claim(stored)

    async def _insert_upload(
        self, transaction: SqlExecutor, upload: Upload, *, at: datetime
    ) -> None:
        await self._run(
            transaction,
            "insert_upload",
            id=upload.id,
            claim_id=upload.claim_id,
            s3_key=upload.key,
            at=at,
        )

    async def _run(
        self, executor: SqlExecutor, query: str, **params: SqlValue
    ) -> list[Row]:
        return await executor.execute(self._queries[query], params)


def _to_params(outcome: Extraction | FailedExtraction) -> dict[str, SqlValue]:
    if isinstance(outcome, FailedExtraction):
        return {
            "fields": Json(value=[]),
            "extraction_failure": outcome.failure.value,
            # Nothing was read, so there was nothing to redact.
            "redacted_key": None,
            "pii_entity_counts": None,
            "has_redaction_failed": False,
            "policy_number": None,
            "date_of_loss": None,
            "at": outcome.failed_at,
        }
    found = {field.key: field.normalised for field in outcome.fields}
    day = found.get(FieldKey.DATE_OF_LOSS)
    rows = [
        {
            "field_key": field.key.value,
            "raw": field.raw,
            "normalised": field.normalised,
            "confidence": None if field.confidence is None else str(field.confidence),
            "boxes": [asdict(box) for box in field.boxes],
        }
        for field in outcome.fields
    ]
    redaction = outcome.redaction
    return {
        "fields": Json(value=rows),
        "extraction_failure": None,
        "redacted_key": None if redaction is None else redaction.key,
        "pii_entity_counts": None
        if redaction is None
        else Json(value=dict(redaction.counts)),
        "has_redaction_failed": redaction is None,
        "policy_number": found.get(FieldKey.POLICY_NUMBER),
        "date_of_loss": None if day is None else date.fromisoformat(day),
        "at": outcome.extracted_at,
    }


@contextmanager
def _translated() -> Generator[None]:
    """Turn the Data API's errors into this port's, by what they mean to a caller."""
    try:
        yield
    except (DatabaseResumingError, DatabaseUnavailableError) as error:
        raise ClaimsUnavailableError(dependency=_DEPENDENCY) from error
    except DataApiError as error:
        raise ClaimsStoreFailedError(dependency=_DEPENDENCY) from error


def _to_failure(stored: str | None) -> ExtractionFailure | None:
    if stored is None:
        return None
    try:
        return ExtractionFailure(stored)
    except ValueError:
        # The first rows held the name of an error instead.
        return failure_named(stored)


def _to_claim(row: Row) -> Claim:
    return Claim(
        id=ClaimId(row["id"]),
        number=ClaimNumber.parse(row["claim_number"]),
        state=ClaimState(row["state"]),
        opened_via=OpenedVia(row["opened_via"]),
        assignee=AdjusterId(row["assignee_sub"]),
        opened_at=row["opened_at"],
        policyholder_name=row["policyholder_name"],
        current_upload_id=None
        if row["current_proof_of_loss_id"] is None
        else UploadId(row["current_proof_of_loss_id"]),
        document_version=row["s3_version_id"],
        extraction_failure=_to_failure(row["extraction_failure"]),
        # NULL while the Claim has no document at all.
        has_redaction_failed=bool(row["redaction_failed"]),
        likely_duplicate=None
        if row["duplicate_number"] is None
        else LikelyDuplicate(
            number=ClaimNumber.parse(row["duplicate_number"]),
            opened_by=row["duplicate_opened_by"],
            acknowledged_at=row["duplicate_acknowledged_at"],
        ),
    )


def _to_awaited_run(row: Row) -> AwaitedRun:
    return AwaitedRun(task_token=row["task_token"], waiting_since=row["extracted_at"])


def _to_field_value(row: Row) -> FieldValue:
    return FieldValue(
        key=FieldKey(row["field_key"]),
        origin=FieldOrigin(row["origin"]),
        raw=row["raw"],
        normalised=row["normalised"],
        confidence=row["confidence"],
        boxes=tuple(Box(**box) for box in row["boxes"] or ()),
    )


def _to_reviewed_field(row: Row) -> ReviewedField:
    return ReviewedField(
        key=FieldKey(row["field_key"]),
        decision=Decision(row["decision"]),
        value=row["value"],
        origin=ValueOrigin(row["value_origin"]),
    )
