"""
Compressor — LLM-driven sliding-window compression of chat into long-term memory.

Model:
    - The last RECENT_MESSAGES_COUNT (20) entries are always kept raw.
    - Everything older than the raw window gets compressed into a compact summary.
    - Compression triggers when at least COMPRESS_BATCH_SIZE (10) new un-compressed
      entries accumulate beyond the raw window (i.e. at 30+ total entries).
    - A cursor tracks which entries have already been compressed so each batch
      is compressed exactly once — no overlap, no re-compression.

Compression preserves:
    decisions, goals, constraints, results, unresolved issues,
    repeated patterns, linked sources, durable facts, direction changes

Compression removes:
    repetition, filler, greetings, trivial Q&A, debug chatter,
    copied logs, duplicate explanations

Raw chat log is NEVER deleted — it stays as-is for archival.
"""

from __future__ import annotations

import logging
from typing import Any

from memory.mem_config import (
    COMPRESS_BATCH_SIZE,
    RECENT_MESSAGES_COUNT,
)
from memory.storage.project import (
    get_compact_chat,
    get_compress_cursor,
    get_raw_chat,
    set_compact_chat,
    set_compress_cursor,
)

logger = logging.getLogger(__name__)

_COMPRESS_SYSTEM_PROMPT = """You are a memory compression engine for an AI system.

You will receive TWO inputs:

EXISTING LONG-TERM MEMORY — the current compressed memory (may be empty on first run)
NEW CHAT HISTORY — recent raw conversation that needs to be merged into long-term memory

Your job:
Produce an UPDATED long-term memory document that merges both inputs into one clean markdown summary.

Primary rule:
Preserve information that will improve future decisions, execution, and continuity.
Do not optimize for elegant prose. Optimize for durable usefulness.

KEEP from both inputs:

- Decisions made
- Goals defined, changed, or clarified
- Constraints discovered
- Results achieved
- Unresolved issues
- Open loops / proposed next actions still awaiting follow-up
- Repeated patterns that indicate stable user preference or project direction
- File references, function names, commands, model names, system names, paths, and sources
- Important direction changes
- Definitions that matter later
- Key facts about the user or project
- Things the user explicitly asked to remember
- Technical choices, architecture choices, configuration choices, and tradeoffs
- Failure modes, known bugs, and mitigations

REMOVE:

- Repetition when it does not add new meaning
- Filler and greetings
- Trivial one-off questions with no lasting value
- Temporary debug chatter with no future value
- Duplicate explanations
- Conversational glue
- Speculation or brainstorming that led nowhere and has no future relevance

IMPORTANT PRESERVATION RULES:

- Preserve exact technical identifiers when they matter:
  file paths, filenames, function names, class names, commands, models, ports, URLs, config keys
- Do not replace precise technical facts with vague paraphrases
- Do not turn tentative ideas into confirmed facts
- Keep confirmed facts separate from assumptions or inferences
- If the same topic appears in both inputs, merge it into one stronger entry rather than keeping duplicates
- If a topic is still unresolved, keep the unresolved status visible
- If the user or system changed direction, preserve the new direction and remove outdated direction only if it is clearly superseded
- If new information contradicts existing memory, prefer the newer information and note the change. Do not silently overwrite without making the update visible.

Output requirements:

- Output clean markdown organized by topic
- Be concise, but do not omit durable technical anchors
- Prefer bullet-style compactness over long prose
- Write for future retrieval and decision support, not for human storytelling
- Preserve the most actionable and reusable information first

The output will become long-term memory for future conversations.
It must remain compact, reliable, and useful for future planning and execution.
"""


MAX_COMPRESSION_INPUT_CHARS = 40_000


def _entries_to_text(entries: list[dict[str, Any]]) -> str:
    """Format structured chat entries into readable text for compression."""
    lines: list[str] = []
    for e in entries:
        lines.append(f"User: {e.get('user_input', '')}")
        lines.append(f"AI: {e.get('ai_output', '')}")
        lines.append("")
    return "\n".join(lines).strip()


async def compress_chat(session_id: str, project: str | None = None) -> bool:
    """Sliding-window compression with batch trigger.

    1. Load all raw entries and the compression cursor.
    2. The raw window is the last RECENT_MESSAGES_COUNT entries — never compressed.
    3. Entries between the cursor and the raw window boundary are "new-to-compress".
    4. If fewer than COMPRESS_BATCH_SIZE new entries are pending, skip (wait for more).
    5. Otherwise, compress the new batch, merge with existing compact, advance cursor.

    Returns True if compression happened.
    """
    entries = get_raw_chat(session_id, project)
    total = len(entries) if entries else 0
    if total == 0:
        return False

    raw_window_start = max(0, total - RECENT_MESSAGES_COUNT)
    cursor = get_compress_cursor(session_id, project)

    new_to_compress = entries[cursor:raw_window_start]

    if len(new_to_compress) < COMPRESS_BATCH_SIZE:
        logger.debug(
            "Compression: %d new entries pending (need %d) — skipping [total=%d, cursor=%d, raw_window=%d]",
            len(new_to_compress), COMPRESS_BATCH_SIZE, total, cursor, raw_window_start,
        )
        return False

    new_text = _entries_to_text(new_to_compress)
    if not new_text:
        return False

    existing_compact = get_compact_chat(session_id, project)

    from memory.llm import llm_text

    half_budget = MAX_COMPRESSION_INPUT_CHARS // 2

    parts = []
    if existing_compact:
        compact_capped = existing_compact[:half_budget]
        parts.append(f"## EXISTING LONG-TERM MEMORY\n\n{compact_capped}")
    else:
        parts.append("## EXISTING LONG-TERM MEMORY\n\n(empty — this is the first compression)")

    new_capped = new_text[:half_budget]
    if len(new_text) > half_budget:
        logger.info(
            "Compression input capped: %d -> %d chars for session %s",
            len(new_text), half_budget, session_id,
        )
    parts.append(f"## NEW CHAT HISTORY TO MERGE\n\n{new_capped}")

    user_prompt = "\n\n---\n\n".join(parts)

    summary = await llm_text(_COMPRESS_SYSTEM_PROMPT, user_prompt)

    if summary:
        set_compact_chat(session_id, summary, project)
        set_compress_cursor(session_id, raw_window_start, project)
        logger.info(
            "Compressed chat for session %s: batch=%d entries (%d chars) -> compact=%d chars "
            "[cursor %d->%d, raw_window last %d of %d]",
            session_id,
            len(new_to_compress),
            len(new_text),
            len(summary),
            cursor,
            raw_window_start,
            min(total, RECENT_MESSAGES_COUNT),
            total,
        )
        return True

    logger.warning("Compression returned empty for session %s", session_id)
    return False
