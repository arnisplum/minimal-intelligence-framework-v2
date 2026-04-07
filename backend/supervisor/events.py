"""
Supervisor Events — lightweight pub/sub for plan progress streaming.

The loop publishes events; SSE endpoints subscribe per plan_id.
Uses asyncio.Queue per subscriber — no external dependencies.

Recent events are buffered per plan so clients connecting after execution
starts (or reconnecting) still receive replay on subscribe.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
from collections import deque
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

_subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}
_BUFFER_MAX = 400
_buffers: dict[str, deque[dict[str, Any]]] = {}


def clear_event_buffer(plan_id: str) -> None:
    """Drop buffered SSE events for a plan (call at start of a new run)."""
    _buffers.pop(plan_id, None)


def subscribe(plan_id: str) -> asyncio.Queue[dict[str, Any]]:
    """Create a new subscriber queue for a plan's events.

    Replays any buffered events for this plan first (same order as emitted).
    """
    q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    buf = _buffers.get(plan_id)
    if buf:
        for item in buf:
            try:
                q.put_nowait(copy.deepcopy(item))
            except asyncio.QueueFull:
                logger.warning("SSE replay queue full for plan %s", plan_id)
                break
    _subscribers.setdefault(plan_id, []).append(q)
    logger.debug("SSE subscriber added for plan %s (total: %d)", plan_id, len(_subscribers[plan_id]))
    return q


def unsubscribe(plan_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
    """Remove a subscriber queue."""
    subs = _subscribers.get(plan_id, [])
    if q in subs:
        subs.remove(q)
    if not subs:
        _subscribers.pop(plan_id, None)


def emit(plan_id: str, event_type: str, data: dict[str, Any]) -> None:
    """Publish an event to all subscribers of a plan. Always buffers for replay."""
    payload = {
        "event": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **data,
    }

    if plan_id not in _buffers:
        _buffers[plan_id] = deque(maxlen=_BUFFER_MAX)
    _buffers[plan_id].append(copy.deepcopy(payload))

    subs = _subscribers.get(plan_id, [])
    for q in subs:
        try:
            q.put_nowait(copy.deepcopy(payload))
        except asyncio.QueueFull:
            logger.warning("SSE queue full for plan %s — dropping event", plan_id)


def emit_step(
    plan_id: str,
    step_id: str,
    status: str,
    description: str = "",
    result: str = "",
    error: str = "",
    elapsed_ms: float = 0,
) -> None:
    """Convenience: emit a step progress event."""
    emit(plan_id, "step", {
        "step_id": step_id,
        "status": status,
        "description": description,
        "result_preview": result[:300] if result else "",
        "error": error[:300] if error else "",
        "elapsed_ms": elapsed_ms,
    })


def emit_plan_status(plan_id: str, status: str, message: str = "") -> None:
    """Convenience: emit a plan-level status change."""
    emit(plan_id, "plan_status", {
        "status": status,
        "message": message,
    })


def format_sse(data: dict[str, Any]) -> str:
    """Format a dict as an SSE message string."""
    event_type = data.get("event", "message")
    json_data = json.dumps(data)
    return f"event: {event_type}\ndata: {json_data}\n\n"
