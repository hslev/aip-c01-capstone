"""A sync Lambda handler drives async code on one loop that survives warm calls."""

import asyncio
import threading
import time
from typing import TYPE_CHECKING

import pytest

from capstone_platform import HandlerRunner

if TYPE_CHECKING:
    from collections.abc import Iterator


MAX_WORKERS = 2


@pytest.fixture
def runner() -> Iterator[HandlerRunner]:
    """A runner with two executor workers, closed after the test."""
    runner = HandlerRunner(max_workers=MAX_WORKERS)
    yield runner
    runner.close()


def test_loop_bound_state_survives_a_second_invocation(runner: HandlerRunner) -> None:
    """A semaphore made on the first call still works on the next (warm) call."""
    holder: list[asyncio.Semaphore] = []

    async def invocation() -> str:
        if not holder:
            holder.append(asyncio.Semaphore(1))
        async with holder[0]:
            await asyncio.sleep(0)
        return "ok"

    assert runner.run(invocation()) == "ok"
    assert runner.run(invocation()) == "ok"


def test_to_thread_fan_out_is_capped_at_max_workers(runner: HandlerRunner) -> None:
    """The default executor is resized, so blocking calls never exceed the limit."""
    lock = threading.Lock()
    running = 0
    peak = 0

    def blocking_call() -> None:
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.02)
        with lock:
            running -= 1

    async def invocation() -> None:
        async with asyncio.TaskGroup() as tg:
            for _ in range(6):
                tg.create_task(asyncio.to_thread(blocking_call))

    runner.run(invocation())

    assert peak == MAX_WORKERS
