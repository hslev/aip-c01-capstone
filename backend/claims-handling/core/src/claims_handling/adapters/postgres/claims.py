"""The ``Claims`` port over the Data API."""

from contextlib import contextmanager
from typing import TYPE_CHECKING

from capstone_platform.data_api import (
    DataApiError,
    DatabaseResumingError,
    DatabaseUnavailableError,
    UniqueViolationError,
)
from claims_handling.application import (
    ClaimAlreadyOpenedError,
    ClaimNotFoundError,
    ClaimsStoreFailedError,
    ClaimsUnavailableError,
)
from claims_handling.domain import (
    AdjusterId,
    Claim,
    ClaimId,
    ClaimNumber,
    ClaimState,
    OpenedVia,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

    from capstone_platform.data_api import DataApi, Row, SqlExecutor, SqlValue
    from claims_handling.domain import NewClaim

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
        policy_number = new_claim.policy_number
        await self._run(
            transaction,
            "insert_claim",
            id=claim.id,
            claim_number=str(claim.number),
            state=claim.state.value,
            opened_via=claim.opened_via.value,
            opening_key=new_claim.opening.key.value,
            assignee_sub=claim.assignee,
            policy_number=None if policy_number is None else policy_number.value,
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
        return claim

    async def _run(
        self, executor: SqlExecutor, query: str, **params: SqlValue
    ) -> list[Row]:
        return await executor.execute(self._queries[query], params)


@contextmanager
def _translated() -> Generator[None]:
    """Turn the Data API's errors into this port's, by what they mean to a caller."""
    try:
        yield
    except (DatabaseResumingError, DatabaseUnavailableError) as error:
        raise ClaimsUnavailableError(dependency=_DEPENDENCY) from error
    except DataApiError as error:
        raise ClaimsStoreFailedError(dependency=_DEPENDENCY) from error


def _to_claim(row: Row) -> Claim:
    return Claim(
        id=ClaimId(row["id"]),
        number=ClaimNumber.parse(row["claim_number"]),
        state=ClaimState(row["state"]),
        opened_via=OpenedVia(row["opened_via"]),
        assignee=AdjusterId(row["assignee_sub"]),
        opened_at=row["opened_at"],
        policyholder_name=row["policyholder_name"],
    )
