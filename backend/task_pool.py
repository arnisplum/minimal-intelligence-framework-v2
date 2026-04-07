"""
Bounded Task Pool — limits concurrent background tasks to prevent resource exhaustion.

Used by brain.py for fire-and-forget memory observation tasks.  Under rapid-fire
messages the pool caps concurrency and drops excess work with a warning.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Coroutine, Any

logger = logging.getLogger(__name__)


class BoundedTaskPool:
    """Async task pool with a concurrency ceiling.

    ``submit()`` starts a task if capacity is available. If the pool is at
    capacity the coroutine is **dropped** (not queued) and a warning is logged.
    This is intentional for non-critical background work like memory storage
    where dropping is preferable to unbounded growth.
    """

    def __init__(self, max_concurrent: int = 3) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._tasks: set[asyncio.Task[None]] = set()
        self._max = max_concurrent

    def submit(self, coro: Coroutine[Any, Any, Any]) -> asyncio.Task[None] | None:
        """Submit a coroutine. Returns the Task, or None if pool is full."""
        if self._semaphore.locked():
            logger.warning(
                "Memory pool full (%d/%d tasks) — dropping task",
                len(self._tasks), self._max,
            )
            coro.close()
            return None
        task = asyncio.create_task(self._run(coro))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _run(self, coro: Coroutine[Any, Any, Any]) -> None:
        async with self._semaphore:
            try:
                await coro
            except Exception:
                logger.exception("Background task failed")


memory_pool = BoundedTaskPool(max_concurrent=3)
