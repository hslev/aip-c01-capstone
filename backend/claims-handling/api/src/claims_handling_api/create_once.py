"""Create one thing per ``Idempotency-Key``, however often the request arrives.

This table is the fast answer to a repeat, and it notices a key sent with other
details. It is no guarantee: whatever is lost here, the request runs again. So each
operation is safe to run twice. The database stores one Claim per key, and a second
upload supersedes the first, which nobody got to use.
"""

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from aws_lambda_powertools.utilities.idempotency import (
    IdempotencyConfig,
    idempotent_function,
)
from aws_lambda_powertools.utilities.idempotency.exceptions import (
    IdempotencyPersistenceLayerError,
)
from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Callable

    from aws_lambda_powertools.utilities.idempotency import BasePersistenceLayer
    from aws_lambda_powertools.utilities.typing import LambdaContext


class _Stored(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    created_id: UUID


_log = logging.getLogger(__name__)

_KEPT_FOR_S = 24 * 60 * 60
# How long an unfinished run may block its retry. A run that takes longer can
# overlap with it, which is safe: see above.
_IN_PROGRESS_FOR_MS = 10_000


@dataclass(frozen=True, slots=True, kw_only=True)
class _ShortLease:
    """The part of a Lambda context Powertools reads, with less time left."""

    context: LambdaContext

    def get_remaining_time_in_millis(self) -> int:
        return min(self.context.get_remaining_time_in_millis(), _IN_PROGRESS_FOR_MS)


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
class CreationRequest:
    """What makes two requests the same one."""

    # Keys of different operations never meet.
    operation: Literal["open-claim", "attach-proof-of-loss"]
    caller: str
    key: str
    # Everything the client chose besides the key.
    body: dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateOnce:
    """Remembers what a key created: its id only, never its details."""

    store: BasePersistenceLayer
    config: IdempotencyConfig = field(default_factory=_config)

    def __call__(
        self,
        request: CreationRequest,
        *,
        context: LambdaContext,
        create: Callable[[], UUID],
    ) -> UUID:
        """Run ``create``, or return the id it gave the first time.

        A failed run forgets the key, so the client may try again with it. A run
        that created something counts as such even if the store then fails.

        Raises:
            IdempotencyValidationError: the key was used with another body.
            IdempotencyAlreadyInProgressError: the first request is still running.
            IdempotencyPersistenceLayerError: the store can't be reached.
        """
        created: list[UUID] = []
        # Without a lease, a run that Lambda killed would block its key for 24 h.
        self.config.register_lambda_context(_ShortLease(context=context))  # ty: ignore[invalid-argument-type] -- Powertools reads only the time left (expires 2027-12-31)

        @idempotent_function(  # ty: ignore[dynamic-function-decorator-return] -- Powertools' decorator is untyped (expires 2027-12-31)
            data_keyword_argument="request",
            persistence_store=self.store,
            config=self.config,
            key_prefix=request.operation,
        )
        def run(*, request: dict[str, Any]) -> dict[str, str]:  # noqa: ARG001 -- Powertools reads it (expires 2027-12-31)
            created.append(create())
            return {"created_id": str(created[0])}

        try:
            stored: object = run(
                request={
                    "caller": request.caller,
                    "key": request.key,
                    "body": request.body,
                }
            )
        except IdempotencyPersistenceLayerError as error:
            if not created:
                raise
            _log.warning(
                "idempotency key not saved", extra={"error_leaf": type(error).__name__}
            )
            return created[0]
        return _Stored.model_validate(stored).created_id
