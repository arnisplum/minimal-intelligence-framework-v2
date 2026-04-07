"""
Memory configuration — paths, constants, and directory management.

All memory data lives under MEMORY_BASE (default ~/.ap/memory/).
This module is the single source of truth for memory paths.
"""

from __future__ import annotations

import os
from pathlib import Path

MEMORY_BASE = Path(os.environ.get("AP_MEMORY_BASE", Path.home() / ".ap" / "memory"))

PROJECT_ROOT = MEMORY_BASE / "project"
SYSTEM_ROOT = MEMORY_BASE / "system"
PERSONAL_ROOT = MEMORY_BASE / "personal"

DEFAULT_PROJECT = os.environ.get("AP_MEMORY_PROJECT", "AP OS-main")

COMPACT_HISTORY_COMPRESS_THRESHOLD_CHARS = 40_000

RECENT_MESSAGES_COUNT = 30
COMPRESS_BATCH_SIZE = 10
COMPRESS_WATERMARK = RECENT_MESSAGES_COUNT + COMPRESS_BATCH_SIZE  # 40

RETRIEVAL_CHAR_BUDGET = 50_000

PROMOTION_IMPORTANCE_THRESHOLD = 0.6


def code_index_root() -> Path:
    """Directory for cached repo overview + module_map (local agent tools).

    Override with env ``AP_CODE_INDEX_ROOT`` for dev output under the repo;
    default: ``MEMORY_BASE / \"code\"`` (typically ~/.ap/memory/code).
    """
    raw = os.environ.get("AP_CODE_INDEX_ROOT", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return MEMORY_BASE / "code"


def ap_repo_root() -> Path:
    """Directory containing `backend/` (AP source tree root). Not the MCP project dir."""
    return Path(__file__).resolve().parents[2]


def project_dir(project: str | None = None) -> Path:
    return PROJECT_ROOT / (project or DEFAULT_PROJECT)


def ensure_project(project: str | None = None) -> None:
    """Create the full directory tree for a specific project."""
    p = project_dir(project)
    for d in (
        p,
        p / "chat_history" / "raw",
        p / "chat_history" / "compact",
        p / "attachments",
    ):
        d.mkdir(parents=True, exist_ok=True)


def ensure_structure() -> None:
    """Create the base directory tree (default project + global dirs)."""
    ensure_project()
    for d in (
        SYSTEM_ROOT,
        PERSONAL_ROOT / "profile",
        PERSONAL_ROOT / "preferences",
        PERSONAL_ROOT / "timeline",
        code_index_root(),
    ):
        d.mkdir(parents=True, exist_ok=True)
