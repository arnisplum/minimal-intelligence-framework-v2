"""
Request Store — in-memory TTL cache for completed pipeline traces.

Allows the frontend to recover a result after an SSE disconnect by polling
GET /requests/{trace_id}/status.

Entries expire after TTL seconds to avoid unbounded memory growth.
"""

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

TTL: float = 300.0  # 5 minutes

_store: dict[str, dict[str, Any]] = {}
_timestamps: dict[str, float] = {}


def _cleanup() -> None:
    """Remove entries older than TTL."""
    now = time.monotonic()
    expired = [k for k, ts in _timestamps.items() if now - ts > TTL]
    for k in expired:
        _store.pop(k, None)
        _timestamps.pop(k, None)
    if expired:
        logger.debug("request_store: cleaned up %d expired entries", len(expired))


def save(trace_id: str, trace: dict[str, Any]) -> None:
    """Store a completed trace keyed by its ID."""
    _cleanup()
    _store[trace_id] = trace
    _timestamps[trace_id] = time.monotonic()


def get(trace_id: str) -> dict[str, Any] | None:
    """Retrieve a stored trace, or None if expired / not found."""
    _cleanup()
    return _store.get(trace_id)
