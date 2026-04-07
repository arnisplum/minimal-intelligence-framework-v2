"""
Classifier — LLM-driven classification of observations.

Determines:
    memory_type   — project / personal / system / ignore
    importance    — 0.0 to 1.0
    sensitivity   — normal / personal / sensitive / restricted
    write_mode    — rewrite / append / edit / regenerate / ignore
    promotion_candidate — whether this should be considered for promotion
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from memory.engine.observer import Observation

logger = logging.getLogger(__name__)


@dataclass
class Classification:
    memory_type: str       # project | personal | system | ignore
    importance: float      # 0.0 - 1.0
    sensitivity: str       # normal | personal | sensitive | restricted
    write_mode: str        # append | rewrite | edit | regenerate | ignore
    promotion_candidate: bool
    summary: str           # one-line summary of what matters


_CLASSIFY_SYSTEM_PROMPT = """You are a memory classification engine for an AI system.

Given an interaction observation, classify it for memory storage.

Return JSON with these fields:
- memory_type: "project" | "personal" | "system" | "ignore"
  - project: relates to the current project work, decisions, architecture, code
  - personal: relates to the user's preferences, identity, or habits
  - system: relates to the environment, tools, or runtime
  - ignore: greetings, trivial Q&A, filler, one-off noise, simple action requests
- importance: float 0.0 to 1.0 (how much this matters for future decisions)
- sensitivity: "normal" | "personal" | "sensitive" | "restricted"
- write_mode: "append" (always for chat history) 
- promotion_candidate: true if this contains a decision, preference, pattern, or durable fact that should persist long-term
- summary: one sentence capturing what matters (empty string if ignore)

Rules:
- Greetings, small talk, and trivial questions = ignore, importance 0.0
- Simple math, trivia, and one-off questions with no project context = ignore
- Short confirmations like "yes", "ok", "proceed", "do it", "execute the plan" = ignore
- Casual requests like "play music", "open youtube", "show me X" = ignore
- Requests for simple output formatting like "make a diagram", "add a number" = ignore
- Architecture decisions, project direction changes = project, high importance
- User expressing preferences or work habits = personal
- Tool/environment discoveries that reveal new capabilities or bugs = system
- When in doubt, prefer ignore over noise storage
- promotion_candidate should be true ONLY for durable facts, decisions, or patterns — not for routine actions
"""


async def classify(obs: Observation) -> Classification:
    """Classify an observation using LLM. Falls back to safe defaults on failure."""
    from memory.llm import llm_json_classifier

    user_prompt = (
        f"User said: {obs.user_input}\n"
        f"AI intent: {obs.intent_summary}\n"
        f"Mode: {obs.mode_used}\n"
        f"Capability: {obs.capability_used or 'none'}\n"
        f"Success: {obs.success}\n"
        f"AI output (truncated): {obs.ai_output[:500]}"
    )

    data = await llm_json_classifier(_CLASSIFY_SYSTEM_PROMPT, user_prompt)

    if not data:
        logger.warning("Classification LLM returned empty — defaulting to ignore")
        return Classification(
            memory_type="ignore",
            importance=0.0,
            sensitivity="normal",
            write_mode="ignore",
            promotion_candidate=False,
            summary="",
        )

    return Classification(
        memory_type=data.get("memory_type", "ignore"),
        importance=float(data.get("importance", 0.0)),
        sensitivity=data.get("sensitivity", "normal"),
        write_mode=data.get("write_mode", "append"),
        promotion_candidate=bool(data.get("promotion_candidate", False)),
        summary=data.get("summary", ""),
    )
