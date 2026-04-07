"""
Personal Memory Storage — profile, preferences, timeline.

Three layers with distinct behaviors:
    Profile    — stable identity (rewrite)
    Preferences — curated values (edit)
    Timeline   — activity log (append-only, NOT used in default reasoning)
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

from memory.mem_config import PERSONAL_ROOT
from memory.storage.base import (
    append_jsonl,
    edit_jsonl,
    read_jsonl,
    read_md,
    write_md,
)

logger = logging.getLogger(__name__)


# -- Profile (rewrite) -------------------------------------------------------

def get_identity() -> str:
    return read_md(PERSONAL_ROOT / "profile" / "identity.md")


def set_identity(content: str) -> None:
    write_md(PERSONAL_ROOT / "profile" / "identity.md", content)
    logger.info("Personal identity rewritten")


def get_core_context() -> str:
    return read_md(PERSONAL_ROOT / "profile" / "core_context.md")


def set_core_context(content: str) -> None:
    write_md(PERSONAL_ROOT / "profile" / "core_context.md", content)
    logger.info("Personal core context rewritten")


def get_full_profile() -> str:
    """Load both identity and core_context for retrieval."""
    parts = []
    identity = get_identity()
    if identity:
        parts.append(identity)
    core = get_core_context()
    if core:
        parts.append(core)
    return "\n\n".join(parts)


# -- Preferences (edit via JSONL) ---------------------------------------------

_PREF_DIR = PERSONAL_ROOT / "preferences"

VALID_CATEGORIES = ("favorites", "likes", "tools_preferences")


def get_preferences(category: str) -> list[dict[str, Any]]:
    if category not in VALID_CATEGORIES:
        logger.warning("Unknown preference category: %s", category)
        return []
    return read_jsonl(_PREF_DIR / f"{category}.jsonl")


def add_preference(category: str, record: dict[str, Any]) -> None:
    if category not in VALID_CATEGORIES:
        logger.warning("Unknown preference category: %s", category)
        return
    append_jsonl(_PREF_DIR / f"{category}.jsonl", record)
    logger.info("Preference added to %s: %s", category, record.get("id", "?"))


def remove_preference(category: str, record_id: str) -> None:
    if category not in VALID_CATEGORIES:
        return
    edit_jsonl(_PREF_DIR / f"{category}.jsonl", record_id, None)
    logger.info("Preference removed from %s: %s", category, record_id)


def get_all_preferences_text() -> str:
    """Load all preferences as a readable string for retrieval."""
    parts = []
    for cat in VALID_CATEGORIES:
        prefs = get_preferences(cat)
        if prefs:
            items = "; ".join(
                p.get("summary", p.get("id", "?")) for p in prefs
            )
            parts.append(f"**{cat}**: {items}")
    return "\n".join(parts) if parts else ""


# -- Timeline (append-only) ---------------------------------------------------

def append_timeline(event: dict[str, Any], day: date | None = None) -> None:
    """Append an event to today's timeline log."""
    day = day or date.today()
    filename = f"{day.isoformat()}.jsonl"
    if "time" not in event:
        event["time"] = datetime.now(timezone.utc).strftime("%H:%M")
    append_jsonl(PERSONAL_ROOT / "timeline" / filename, event)


def get_timeline(day: date | None = None) -> list[dict[str, Any]]:
    day = day or date.today()
    filename = f"{day.isoformat()}.jsonl"
    return read_jsonl(PERSONAL_ROOT / "timeline" / filename)


# -- Memory Rules (read-only reference) ---------------------------------------

def get_memory_rules() -> str:
    return read_md(PERSONAL_ROOT / "memory_rules.md")
