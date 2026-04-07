"""
Observer — intake from pipeline results.

After each pipeline execution, brain.py calls observe() to capture
the interaction as a structured Observation.

Also provides extract_turn_meta() for lightweight per-turn metadata
extraction (rule-based, no LLM).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

AI_OUTPUT_STORAGE_LIMIT = 12_000

# ---------------------------------------------------------------------------
# turn_meta extraction — rule-based, runs in background after response
# ---------------------------------------------------------------------------

_FILLER_PREFIXES = (
    "yes", "no", "sure", "ok", "good", "great", "right",
    "here", "let me", "i'll", "alright", "absolutely",
    "certainly", "of course",
)

_NEXT_ACTION_PATTERNS = [
    re.compile(
        r"(?:if you (?:want|like),?\s*)?(?:i can (?:also |next )?|want me to |"
        r"do you want me to |shall i |i could (?:also )?)"
        r"(.+?)(?:\.\s*$|\.$|$)",
        re.I | re.MULTILINE,
    ),
]

_ARTIFACT_PATTERNS = [
    re.compile(r"`([a-zA-Z_/][a-zA-Z0-9_./]*(?:\.\w+)?(?:\(\))?)`"),
    re.compile(r"(?:backend|frontend|memory|tools)/[\w/.]+(?:\.\w+)?"),
]


def _extract_summary(ai_output: str) -> str:
    """First substantive sentence, skipping filler openers."""
    for line in ai_output.strip().splitlines():
        stripped = line.strip().lstrip("#*-> ")
        if not stripped:
            continue
        if len(stripped) < 10:
            continue
        if any(stripped.lower().startswith(p) for p in _FILLER_PREFIXES):
            continue
        return stripped[:200]
    for line in ai_output.strip().splitlines():
        if line.strip():
            return line.strip()[:200]
    return ""


def _extract_proposed_action(ai_output: str) -> str:
    """Extract and normalize a proposed next action from the tail."""
    tail = ai_output[-800:]
    for pat in _NEXT_ACTION_PATTERNS:
        m = pat.search(tail)
        if m:
            action = m.group(1).strip().rstrip(".")
            if action:
                return action[0].upper() + action[1:]
    return ""


def extract_turn_meta(user_input: str, ai_output: str) -> dict[str, Any]:
    """Lightweight per-turn metadata extraction (pure regex, no LLM).

    Returns a dict with: result_summary, proposed_next_action,
    open_loop, done_status, artifacts.
    """
    meta: dict[str, Any] = {
        "result_summary": "",
        "proposed_next_action": "",
        "open_loop": "",
        "done_status": "none",
        "artifacts": [],
    }
    if not ai_output:
        return meta

    meta["result_summary"] = _extract_summary(ai_output)
    meta["proposed_next_action"] = _extract_proposed_action(ai_output)

    if meta["proposed_next_action"]:
        meta["open_loop"] = "Waiting for user confirmation"
        meta["done_status"] = "partial"
    elif ai_output.strip():
        meta["done_status"] = "complete"

    artifacts: set[str] = set()
    for pat in _ARTIFACT_PATTERNS:
        artifacts.update(pat.findall(ai_output))
    meta["artifacts"] = sorted(artifacts)[:10]

    return meta


# ---------------------------------------------------------------------------
# Observation dataclass
# ---------------------------------------------------------------------------

@dataclass
class Observation:
    """A single interaction captured from the pipeline."""
    timestamp: str
    session_id: str
    user_input: str
    intent_summary: str
    mode_used: str
    capability_used: str | None
    ai_output: str
    success: bool
    confidence: float
    project: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def observe(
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
) -> Observation:
    """Build an Observation from pipeline results."""
    return Observation(
        timestamp=datetime.now(timezone.utc).isoformat(),
        session_id=session_id,
        user_input=user_input,
        intent_summary=intent_summary,
        mode_used=mode_used,
        capability_used=capability_used,
        ai_output=ai_output[:AI_OUTPUT_STORAGE_LIMIT],
        success=success,
        confidence=confidence,
        project=project,
        metadata=metadata or {},
    )
