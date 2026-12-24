"""Open one Claim per ``Idempotency-Key``, however often the request arrives."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from uuid import UUID

from aws_lambda_powertools.utilities.idempotency import (
    IdempotencyConfig,
    idempotent_function,
)
from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Callable

    from aws_lambda_powertools.utilities.idempotency import BasePersistenceLayer
    from aws_lambda_powertools.utilities.typing import LambdaContext


class _Stored(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    claim_id: UUID


_KEPT_FOR_S = 24 * 60 * 60


def _config() -> IdempotencyConfig:
    return IdempotencyConfig(
        # Per caller: a key someone else used must not lead to their Claim.
        event_key_jmespath="[caller, key]",
        # The same key with other details is a client bug, not a retry. The random
        # key is part of this hash, so nobody can guess a policy number from it.
        payload_validation_jmespath="@",
        raise_on_no_idempotency_key=True,
        expires_after_seconds=_KEPT_FOR_S,
        hash_function="sha256",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenOnce:
    """Remembers which Claim a key opened: its id only, never its details."""

    store: BasePersistenceLayer
    config: IdempotencyConfig = field(default_factory=_config)

    def __call__(
        self,
        *,
        caller: str,
        key: str,
        body: dict[str, Any],
        context: LambdaContext,
        open_claim: Callable[[], UUID],
    ) -> UUID:
        """Run ``open_claim``, or return the id it gave the first time.

        A failed run forgets the key, so the client may try again with it.

        Raises:
            IdempotencyValidationError: the key was used with another body.
            IdempotencyAlreadyInProgressError: the first request is still running.
            IdempotencyPersistenceLayerError: the store can't be reached.
        """
        # Lets a run that Lambda killed expire with the invocation, not after 24 h.
        self.config.register_lambda_context(context)

        @idempotent_function(  # ty: ignore[dynamic-function-decorator-return] -- Powertools' decorator is untyped (expires 2027-12-31)
            data_keyword_argument="request",
            persistence_store=self.store,
            config=self.config,
            key_prefix="open-claim",
        )
        def run(*, request: dict[str, Any]) -> dict[str, str]:  # noqa: ARG001 -- Powertools reads it (expires 2027-12-31)
            return {"claim_id": str(open_claim())}

        stored: object = run(request={"caller": caller, "key": key, "body": body})
        return _Stored.model_validate(stored).claim_id
