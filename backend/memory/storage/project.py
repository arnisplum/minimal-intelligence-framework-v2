"""
Project Memory Storage — CRUD for per-project memory files.

Structure per project:
    main.md             — rewrite-based working truth
    compact_history.md  — regenerated summaries
    linked_files.md     — important file references
    chat_history/raw/   — append-only session logs
    chat_history/compact/ — LLM-compressed summaries
    attachments/index.jsonl — structured file registry
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from memory.mem_config import project_dir
from memory.storage.base import (
    append_jsonl,
    append_md,
    edit_jsonl,
    read_json,
    read_jsonl,
    read_md,
    write_json,
    write_md,
)

logger = logging.getLogger(__name__)


# -- main.md (rewrite) -------------------------------------------------------

def get_main(project: str | None = None) -> str:
    return read_md(project_dir(project) / "main.md")


def set_main(content: str, project: str | None = None) -> None:
    write_md(project_dir(project) / "main.md", content)
    logger.info("Project main.md rewritten")


# -- compact_history.md (regenerate) ------------------------------------------

def get_compact_history(project: str | None = None) -> str:
    return read_md(project_dir(project) / "compact_history.md")


def set_compact_history(content: str, project: str | None = None) -> None:
    write_md(project_dir(project) / "compact_history.md", content)
    logger.info("Compact history regenerated")


# -- linked_files.md (edit) ---------------------------------------------------

def get_linked_files(project: str | None = None) -> str:
    return read_md(project_dir(project) / "linked_files.md")


def set_linked_files(content: str, project: str | None = None) -> None:
    write_md(project_dir(project) / "linked_files.md", content)


# -- chat_history/raw (append) ------------------------------------------------

def append_raw_chat(
    session_id: str,
    entry: dict[str, Any],
    project: str | None = None,
) -> None:
    """Append one interaction record to the raw chat log for a session."""
    path = project_dir(project) / "chat_history" / "raw" / f"{session_id}.jsonl"
    append_jsonl(path, entry)


def get_raw_chat(session_id: str, project: str | None = None) -> list[dict[str, Any]]:
    path = project_dir(project) / "chat_history" / "raw" / f"{session_id}.jsonl"
    return read_jsonl(path)


def get_raw_chat_text(session_id: str, project: str | None = None) -> str:
    path = project_dir(project) / "chat_history" / "raw" / f"{session_id}.jsonl"
    return read_md(path)


# -- chat_history/compact (regenerate) ----------------------------------------

def get_compact_chat(session_id: str, project: str | None = None) -> str:
    path = project_dir(project) / "chat_history" / "compact" / f"{session_id}.md"
    return read_md(path)


def set_compact_chat(session_id: str, summary: str, project: str | None = None) -> None:
    path = project_dir(project) / "chat_history" / "compact" / f"{session_id}.md"
    write_md(path, summary)
    logger.info("Compact chat saved for session %s", session_id)


def get_compress_cursor(session_id: str, project: str | None = None) -> int:
    """Return the raw-entry index up to which compression has been applied."""
    path = project_dir(project) / "chat_history" / "compact" / f"{session_id}.cursor.json"
    data = read_json(path)
    return data.get("compressed_up_to", 0) if isinstance(data, dict) else 0


def set_compress_cursor(session_id: str, cursor: int, project: str | None = None) -> None:
    path = project_dir(project) / "chat_history" / "compact" / f"{session_id}.cursor.json"
    write_json(path, {"compressed_up_to": cursor})


# -- attachments/index.jsonl (edit) -------------------------------------------

def get_attachments(project: str | None = None) -> list[dict[str, Any]]:
    return read_jsonl(project_dir(project) / "attachments" / "index.jsonl")


def add_attachment(record: dict[str, Any], project: str | None = None) -> None:
    append_jsonl(project_dir(project) / "attachments" / "index.jsonl", record)


def update_attachment(record_id: str, record: dict[str, Any] | None, project: str | None = None) -> None:
    edit_jsonl(project_dir(project) / "attachments" / "index.jsonl", record_id, record)


# -- task frame (rewrite, ephemeral) ------------------------------------------

def update_task_frame(
    task: str,
    project: str | None = None,
    why: str = "",
    goal: str = "",
) -> None:
    """Update the current task context inside the project main working area."""
    lines = [f"# Current Task\n{task}"]
    if why:
        lines.append(f"## Why\n{why}")
    if goal:
        lines.append(f"## Definition of Done\n{goal}")
    path = project_dir(project) / "task_frame.md"
    write_md(path, "\n\n".join(lines))
    logger.info("Task frame updated")


def get_task_frame(project: str | None = None) -> str:
    return read_md(project_dir(project) / "task_frame.md")
