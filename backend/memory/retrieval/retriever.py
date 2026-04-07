"""
Retriever — builds M_relevant for the decision layer.

Retrieval order:
    1. Personal profile (always loaded — small, stable)
    2. Project main.md (working truth)
    3. Recent conversation (last N raw messages — live session context)
    4. Long-term memory (compact chat summary — compressed past conversations)
    5. Project compact_history.md (if historical context needed)
    6. AP runtime anchor line (code root, vault, scan — policy-controlled)
    7. Host/runtime detail scan when task matches policy triggers
    8. Linked files / preferences (if task-relevant)

The AI always sees recent chat so it can track the live conversation.
Long-term memory (compact) covers everything before the recent window.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from memory.mem_config import RETRIEVAL_CHAR_BUDGET, RECENT_MESSAGES_COUNT
from policy_loader import PolicyRetrieval

logger = logging.getLogger(__name__)

# Cap Obsidian workspace map so M stays within retrieval budget (Phase 9).
_WORKSPACE_MAP_MAX_CHARS = 4000


def _load_workspace_map_text() -> str:
    """Read System/Workspaces.md from the configured Obsidian vault, if any."""
    from pathlib import Path

    from policy_loader import PolicyObsidian

    root = PolicyObsidian.vault_path()
    if not root:
        return ""
    path = Path(root) / "System" / "Workspaces.md"
    if not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    if len(text) > _WORKSPACE_MAP_MAX_CHARS:
        text = text[:_WORKSPACE_MAP_MAX_CHARS] + "\n…"
    return text


def _resolved_code_root() -> str:
    from pathlib import Path

    from config import settings
    from memory.mem_config import ap_repo_root

    raw = (settings.ap_code_root or "").strip()
    if raw:
        return str(Path(raw).expanduser().resolve())
    return str(ap_repo_root().resolve())


def _task_matches_runtime_triggers(task_lower: str) -> bool:
    for t in PolicyRetrieval.system_context_triggers:
        if t in task_lower:
            return True
    return False


_LEGACY_SYSTEM_SIGNALS = (
    "tool",
    "system",
    "capability",
    "mcp",
    "install",
    "run",
    "execute",
    "scan",
)


def _budget_append(sections: list[str], label: str, content: str, remaining: int) -> int:
    """Append content if it fits within the remaining budget."""
    if not content or remaining <= 0:
        return remaining
    trimmed = content[:remaining]
    sections.append(f"## {label}\n{trimmed}")
    used = len(trimmed)
    logger.debug("Retrieval: loaded %s (%d chars, %d remaining)", label, used, remaining - used)
    return remaining - used


NEAR_RECENT_COUNT = 3
NEAR_RECENT_AI_LIMIT = 6_000
OLDER_AI_HEAD = 800
OLDER_AI_TAIL = 700


def _truncate_ai(text: str, is_near_recent: bool) -> str:
    """Truncate assistant text.

    The last NEAR_RECENT_COUNT turns get a generous limit so proposals,
    plans, and summaries survive through a few confirmation rounds.
    Older turns get a compact head+tail to save budget.
    """
    if not text:
        return text
    limit = NEAR_RECENT_AI_LIMIT if is_near_recent else OLDER_AI_HEAD + OLDER_AI_TAIL
    if len(text) <= limit:
        return text
    if is_near_recent:
        return text[:NEAR_RECENT_AI_LIMIT] + "..."
    return text[:OLDER_AI_HEAD] + "\n[...]\n" + text[-OLDER_AI_TAIL:]


def _format_turn_meta(meta: dict) -> str:
    """Format turn_meta into a compact context line for retrieval."""
    parts = []
    if meta.get("proposed_next_action"):
        parts.append(f"Proposed next: {meta['proposed_next_action']}")
    if meta.get("open_loop"):
        parts.append(f"Open loop: {meta['open_loop']}")
    if meta.get("artifacts"):
        parts.append(f"Artifacts: {', '.join(meta['artifacts'][:5])}")
    if not parts:
        return ""
    return f"[Turn context: {'; '.join(parts)}]"


def _format_recent_chat(entries: list[dict]) -> str:
    """Format raw chat entries into readable conversation for the AI.

    The last NEAR_RECENT_COUNT turns get generous AI text limits so
    proposals and plans survive through confirmation rounds.
    turn_meta from those turns is surfaced as structured context lines.
    """
    lines = []
    last_idx = len(entries) - 1
    near_recent_start = max(0, len(entries) - NEAR_RECENT_COUNT)

    for i, e in enumerate(entries):
        user = e.get("user_input", "")
        ai = e.get("ai_output", e.get("output_preview", ""))
        ai = _truncate_ai(ai, is_near_recent=(i >= near_recent_start))
        lines.append(f"User: {user}")
        lines.append(f"AI: {ai}")

        meta = e.get("turn_meta")
        if meta and i >= near_recent_start:
            meta_line = _format_turn_meta(meta)
            if meta_line:
                lines.append(meta_line)

        lines.append("")
    return "\n".join(lines).strip()


@dataclass
class RetrievalResult:
    """Split retrieval output for proper LLM message formatting.

    static_context: profile, project, compressed memory, history, etc.
                    Goes into system messages.
    recent_turns:   last N raw conversation entries with AI text truncated.
                    Goes into real user/assistant message turns.
    """
    static_context: str = ""
    recent_turns: list[dict[str, Any]] = field(default_factory=list)


def _prepare_recent_turns(entries: list[dict]) -> list[dict[str, Any]]:
    """Truncate AI output in raw entries for use as LLM conversation turns."""
    result: list[dict[str, Any]] = []
    near_recent_start = max(0, len(entries) - NEAR_RECENT_COUNT)

    for i, e in enumerate(entries):
        user = e.get("user_input", "")
        ai = e.get("ai_output", e.get("output_preview", ""))
        ai = _truncate_ai(ai, is_near_recent=(i >= near_recent_start))
        result.append({"user_input": user, "ai_output": ai})

    return result


async def retrieve(
    task: str,
    project: str | None = None,
    session_id: str = "default",
) -> str:
    """Build M_relevant from memory tiers.

    Returns a single string the Decision layer can consume as M.
    Runs independent file reads in parallel via asyncio.to_thread.
    """
    from memory.storage.personal import get_full_profile, get_all_preferences_text
    from memory.storage.project import (
        get_main,
        get_task_frame,
        get_linked_files,
        get_compact_chat,
        get_compact_history,
        get_raw_chat,
    )
    from memory.storage.system import (
        build_runtime_context_detail,
        build_runtime_line,
        get_capabilities,
        is_scan_done,
    )
    from policy_loader import PolicyObsidian

    # Kick off the always-needed reads in parallel (sync I/O → thread pool)
    profile_fut = asyncio.to_thread(get_full_profile)
    main_fut = asyncio.to_thread(get_main, project)
    raw_chat_fut = asyncio.to_thread(get_raw_chat, session_id, project)
    compact_chat_fut = asyncio.to_thread(get_compact_chat, session_id, project)
    workspace_map_fut = asyncio.to_thread(_load_workspace_map_text)

    profile, main, raw_entries, compact_chat, workspace_map = await asyncio.gather(
        profile_fut, main_fut, raw_chat_fut, compact_chat_fut, workspace_map_fut,
    )

    sections: list[str] = []
    budget = RETRIEVAL_CHAR_BUDGET

    # 1. Personal profile (always — small and stable)
    budget = _budget_append(sections, "Personal Context", profile, budget)

    # 2. Project main.md (working truth — highest priority)
    budget = _budget_append(sections, "Project Context", main, budget)

    # 2b. Obsidian workspace map (vault paths vs external projects)
    if workspace_map:
        budget = _budget_append(sections, "Workspace map (Obsidian)", workspace_map, budget)

    # 2c. One-line anchor: codebase root + vault + scan (policy.json → retrieval)
    if PolicyRetrieval.always_include_runtime_line:
        line = build_runtime_line(_resolved_code_root(), PolicyObsidian.vault_path())
        budget = _budget_append(sections, "AP runtime (anchor)", line, budget)

    # 3. Recent conversation (last N raw messages — live session tracking)
    raw_count = len(raw_entries) if raw_entries else 0
    if raw_entries:
        recent = raw_entries[-RECENT_MESSAGES_COUNT:]
        recent_text = _format_recent_chat(recent)
        if recent_text:
            budget = _budget_append(sections, "Recent Conversation", recent_text, budget)

    # 4. Long-term memory (compact chat — compressed past conversations)
    #    Only load if there are older turns NOT covered by the raw window.
    if compact_chat and raw_count > RECENT_MESSAGES_COUNT:
        budget = _budget_append(sections, "Long-Term Session Memory", compact_chat, budget)

    # 5. Compact history (if budget allows)
    if budget > 500:
        history = get_compact_history(project)
        if history and "No history entries yet" not in history:
            budget = _budget_append(sections, "Project History", history, budget)

    # 6. Host / runtime snapshot (scan under ~/.ap/memory/system/)
    task_lower = task.lower()
    if is_scan_done():
        if _task_matches_runtime_triggers(task_lower):
            detail = build_runtime_context_detail(PolicyRetrieval.runtime_detail_max_chars)
            budget = _budget_append(sections, "Host & AP runtime (detail)", detail, budget)
        elif any(s in task_lower for s in _LEGACY_SYSTEM_SIGNALS):
            caps = get_capabilities()
            if caps:
                caps_text = "\n".join(f"- {k}: {v}" for k, v in caps.items())
                budget = _budget_append(sections, "System Capabilities", caps_text, budget)

    # 7. Linked files (if task seems file-related)
    file_signals = ("file", "read", "write", "path", "document", "repo", "pdf")
    if any(s in task_lower for s in file_signals):
        linked = get_linked_files(project)
        if linked and "No linked files yet" not in linked:
            budget = _budget_append(sections, "Linked Files", linked, budget)

    # 8. Preferences (if personal context seems useful)
    personal_signals = ("prefer", "like", "favorite", "style", "habit")
    if any(s in task_lower for s in personal_signals):
        prefs = get_all_preferences_text()
        if prefs:
            budget = _budget_append(sections, "Preferences", prefs, budget)

    combined = "\n\n".join(sections)
    logger.info("Retrieved memory: %d chars (%d budget remaining)", len(combined), budget)
    return combined


async def retrieve_split(
    task: str,
    project: str | None = None,
    session_id: str = "default",
) -> RetrievalResult:
    """Build split retrieval: static context + recent turns (separate).

    Static context (profile, project, compressed memory, etc.) goes into
    system messages. Recent turns are returned as a list for the caller
    to format as real user/assistant LLM messages.

    Recent conversation is NOT counted against the retrieval budget
    because it is delivered as separate message turns.
    """
    from memory.storage.personal import get_full_profile, get_all_preferences_text
    from memory.storage.project import (
        get_main,
        get_linked_files,
        get_compact_chat,
        get_compact_history,
        get_raw_chat,
    )
    from memory.storage.system import (
        build_runtime_context_detail,
        build_runtime_line,
        get_capabilities,
        is_scan_done,
    )
    from policy_loader import PolicyObsidian

    profile_fut = asyncio.to_thread(get_full_profile)
    main_fut = asyncio.to_thread(get_main, project)
    raw_chat_fut = asyncio.to_thread(get_raw_chat, session_id, project)
    compact_chat_fut = asyncio.to_thread(get_compact_chat, session_id, project)
    workspace_map_fut = asyncio.to_thread(_load_workspace_map_text)

    profile, main, raw_entries, compact_chat, workspace_map = await asyncio.gather(
        profile_fut, main_fut, raw_chat_fut, compact_chat_fut, workspace_map_fut,
    )

    sections: list[str] = []
    budget = RETRIEVAL_CHAR_BUDGET

    # 1. Personal profile
    budget = _budget_append(sections, "Personal Context", profile, budget)

    # 2. Project main.md
    budget = _budget_append(sections, "Project Context", main, budget)

    # 2b. Obsidian workspace map
    if workspace_map:
        budget = _budget_append(sections, "Workspace map (Obsidian)", workspace_map, budget)

    # 2c. AP runtime anchor line
    if PolicyRetrieval.always_include_runtime_line:
        line = build_runtime_line(_resolved_code_root(), PolicyObsidian.vault_path())
        budget = _budget_append(sections, "AP runtime (anchor)", line, budget)

    # 3. Long-term session memory (compressed past turns)
    raw_count = len(raw_entries) if raw_entries else 0
    if compact_chat and raw_count > RECENT_MESSAGES_COUNT:
        budget = _budget_append(sections, "Long-Term Session Memory", compact_chat, budget)

    # 4. Compact history
    if budget > 500:
        history = get_compact_history(project)
        if history and "No history entries yet" not in history:
            budget = _budget_append(sections, "Project History", history, budget)

    # 5. Host / runtime snapshot
    task_lower = task.lower()
    if is_scan_done():
        if _task_matches_runtime_triggers(task_lower):
            detail = build_runtime_context_detail(PolicyRetrieval.runtime_detail_max_chars)
            budget = _budget_append(sections, "Host & AP runtime (detail)", detail, budget)
        elif any(s in task_lower for s in _LEGACY_SYSTEM_SIGNALS):
            caps = get_capabilities()
            if caps:
                caps_text = "\n".join(f"- {k}: {v}" for k, v in caps.items())
                budget = _budget_append(sections, "System Capabilities", caps_text, budget)

    # 6. Linked files
    file_signals = ("file", "read", "write", "path", "document", "repo", "pdf")
    if any(s in task_lower for s in file_signals):
        linked = get_linked_files(project)
        if linked and "No linked files yet" not in linked:
            budget = _budget_append(sections, "Linked Files", linked, budget)

    # 7. Preferences
    personal_signals = ("prefer", "like", "favorite", "style", "habit")
    if any(s in task_lower for s in personal_signals):
        prefs = get_all_preferences_text()
        if prefs:
            budget = _budget_append(sections, "Preferences", prefs, budget)

    static_context = "\n\n".join(sections)

    # Recent turns — separate from budget, delivered as LLM message turns
    recent_turns: list[dict[str, Any]] = []
    if raw_entries:
        recent = raw_entries[-RECENT_MESSAGES_COUNT:]
        recent_turns = _prepare_recent_turns(recent)

    logger.info(
        "Retrieved split: static=%d chars (%d budget remaining), recent_turns=%d",
        len(static_context), budget, len(recent_turns),
    )
    return RetrievalResult(static_context=static_context, recent_turns=recent_turns)
