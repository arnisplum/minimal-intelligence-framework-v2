"""
Router — dispatches classified observations to the correct storage layer.

ALL chat is ALWAYS saved to raw history — no filtering.
Raw history is the complete conversation archive.
Classification only controls promotion (what gets elevated to main.md etc.),
never what gets stored.
"""

from __future__ import annotations

import logging

from memory.engine.classifier import Classification
from memory.engine.observer import Observation, extract_turn_meta
from memory.storage.project import append_raw_chat

logger = logging.getLogger(__name__)


async def route(obs: Observation, cls: Classification) -> None:
    """Always write to raw chat. Classification metadata is stored alongside
    for future compression and promotion decisions."""

    turn_meta = extract_turn_meta(obs.user_input, obs.ai_output)

    chat_entry = {
        "timestamp": obs.timestamp,
        "user_input": obs.user_input,
        "ai_output": obs.ai_output,
        "intent": obs.intent_summary,
        "mode": obs.mode_used,
        "capability": obs.capability_used,
        "success": obs.success,
        "confidence": obs.confidence,
        "turn_meta": turn_meta,
        "classification": {
            "type": cls.memory_type,
            "importance": cls.importance,
            "sensitivity": cls.sensitivity,
            "promotion_candidate": cls.promotion_candidate,
            "summary": cls.summary,
        },
    }

    append_raw_chat(
        session_id=obs.session_id,
        entry=chat_entry,
        project=obs.project,
    )
    logger.debug(
        "Saved to raw chat: type=%s importance=%.2f meta=%s",
        cls.memory_type,
        cls.importance,
        {k: v for k, v in turn_meta.items() if v},
    )
