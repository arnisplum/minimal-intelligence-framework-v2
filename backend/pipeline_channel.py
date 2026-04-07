"""
Pipeline Channel — async event bus for streaming pipeline progress.

Any pipeline layer (executor, agent loop, supervisor) can push events to the
channel.  The SSE consumer in brain.process_stream() drains events and converts
them to Server-Sent Events for the frontend.

Non-streaming callers pass channel=None; all emit() calls become no-ops.

Also provides:
    - Heartbeat: periodic keepalive events to prevent proxy/browser timeouts.
    - Cancellation: cooperative flag checked by producers to stop early
      when the client disconnects.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncGenerator
from typing import Any

logger = logging.getLogger(__name__)


class PipelineChannel:
    """Async event channel backed by an asyncio.Queue.

    Usage::

        channel = PipelineChannel()

        # Producer (any pipeline layer):
        await channel.emit("token", {"text": "Hello"})
        await channel.emit("tool_start", {"capability": "web.search"})
        await channel.close()

        # Consumer (process_stream):
        async for event in channel.events():
            yield _sse(event["event"], event)
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._closed = False
        self._heartbeat_task: asyncio.Task[None] | None = None
        self._cancelled = asyncio.Event()

    # ------------------------------------------------------------------
    # Core event API
    # ------------------------------------------------------------------

    async def emit(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        """Push an event into the channel. No-op after close()."""
        if self._closed:
            return
        await self._queue.put({"event": event_type, **(data or {})})

    async def close(self) -> None:
        """Signal end-of-stream. Terminates the events() async iterator."""
        self.stop_heartbeat()
        self._closed = True
        await self._queue.put({"event": "_done"})

    async def events(self) -> AsyncGenerator[dict[str, Any], None]:
        """Async iterator that yields events until close() is called."""
        while True:
            event = await self._queue.get()
            if event.get("event") == "_done":
                break
            yield event

    # ------------------------------------------------------------------
    # Heartbeat — keeps the SSE connection alive during long operations
    # ------------------------------------------------------------------

    def start_heartbeat(self, interval: float = 5.0) -> None:
        """Spawn a background task that emits heartbeat events."""
        if self._heartbeat_task and not self._heartbeat_task.done():
            return
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop(interval))

    def stop_heartbeat(self) -> None:
        """Cancel the heartbeat background task."""
        if self._heartbeat_task and not self._heartbeat_task.done():
            self._heartbeat_task.cancel()
            self._heartbeat_task = None

    async def _heartbeat_loop(self, interval: float) -> None:
        t_start = time.perf_counter()
        try:
            while not self._closed:
                await asyncio.sleep(interval)
                if not self._closed:
                    elapsed = round((time.perf_counter() - t_start) * 1000)
                    await self.emit("heartbeat", {"elapsed_ms": elapsed})
        except asyncio.CancelledError:
            pass

    # ------------------------------------------------------------------
    # Cancellation — cooperative flag for early stop on client disconnect
    # ------------------------------------------------------------------

    def cancel(self) -> None:
        """Signal that the client has disconnected / user cancelled."""
        self._cancelled.set()

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled.is_set()

    @property
    def is_closed(self) -> bool:
        return self._closed
