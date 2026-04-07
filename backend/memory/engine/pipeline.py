"""
Memory Engine Pipeline — orchestrates the full memory processing flow.

    observe -> classify -> route -> write -> compress -> promote

Called by brain.py after each pipeline execution completes.
"""

from __future__ import annotations

import logging
from typing import Any

from memory.engine.observer import Observation, observe
from memory.engine.classifier import classify
from memory.routing.router import route
from memory.compression.compressor import compress_chat
from memory.promotion.promoter import check_and_promote

logger = logging.getLogger(__name__)


async def observe_and_process(
    user_input: str,
    session_id: str,
    intent_summary: str,
    mode_used: str,
    capability_used: str | None,
    ai_output: str,
    success: bool,
    confidence: float,
    project: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Full memory engine pipeline: observe -> classify -> route -> compress -> promote.

    This is fire-and-forget from brain.py's perspective — errors are logged,
    never propagated to the user response.
    """
    try:
        # 1. Observe
        obs = observe(
            user_input=user_input,
            session_id=session_id,
            intent_summary=intent_summary,
            mode_used=mode_used,
            capability_used=capability_used,
            ai_output=ai_output,
            success=success,
            confidence=confidence,
            project=project,
            metadata=metadata,
        )

        # 2. Classify
        cls = await classify(obs)
        logger.debug(
            "Classified: type=%s importance=%.2f promote=%s",
            cls.memory_type, cls.importance, cls.promotion_candidate,
        )

        # 3. Route (writes to storage)
        await route(obs, cls)

        # 4. Compress (if raw chat is getting large)
        compressed = await compress_chat(session_id, project)
        if compressed:
            logger.info("Chat compression triggered for session %s", session_id)

        # 5. Promote (if classification warrants it)
        await check_and_promote(obs, cls, project)

    except Exception:
        logger.exception("Memory engine pipeline failed — non-fatal, continuing")
