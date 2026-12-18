"""Run async code from a sync Lambda handler on one long-lived event loop (#23)."""

import asyncio
import contextvars
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Coroutine


class HandlerRunner:
    """One event loop per execution environment, reused across warm invocations.

    Lambda handlers can't be ``async``, and ``asyncio.run`` closes its loop after
    each call, which breaks anything loop-bound cached between invocations.
    Create one at module scope and call ``run`` from the handler.

    ``max_workers`` sizes the loop's default executor, which every
    ``asyncio.to_thread`` call uses. Derive it from the same setting as the
    adapters' semaphores and botocore's ``max_pool_connections``.
    """

    def __init__(self, *, max_workers: int) -> None:
        """Prepare the runner; the loop starts on the first ``run``."""
        self._runner = asyncio.Runner()
        self._max_workers = max_workers
        self._started = False

    def run[T](self, coro: Coroutine[Any, Any, T]) -> T:
        """Run ``coro`` to completion, each call in a fresh copy of the context."""
        if not self._started:
            executor = ThreadPoolExecutor(max_workers=self._max_workers)
            self._runner.get_loop().set_default_executor(executor)
            self._started = True
        return self._runner.run(coro, context=contextvars.copy_context())

    def close(self) -> None:
        """Shut the loop and its executor down (tests; Lambda never needs it)."""
        self._runner.close()
