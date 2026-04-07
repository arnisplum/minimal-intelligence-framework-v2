"""
Register code.repo_snapshot, code.refresh_index, code.subsystem_overview.

Imported from ``local_agent_tools`` package ``__init__`` so ``@register_tool`` runs.
"""

from __future__ import annotations

import logging
from typing import Any

from tool_router import register_tool

logger = logging.getLogger(__name__)


@register_tool("code.repo_snapshot", primary_arg="detail")
async def repo_snapshot(detail: str = "summary", **_kw: Any) -> dict[str, Any]:
    """Return cached repo overview + module_map (built by code.refresh_index).

    detail: \"summary\" (default) or \"full\" — see policy repo_index.*_max_chars caps.
    """
    from local_agent_tools.repo_index import read_snapshot_text

    d = (detail or "summary").strip().lower()
    if d not in ("summary", "full"):
        d = "summary"

    snap = read_snapshot_text(d)
    if snap["ok"]:
        return {"success": True, "result": snap["text"], "error": None}
    return {"success": False, "result": None, "error": snap["text"]}


@register_tool("code.refresh_index", primary_arg="max_metadata_files")
async def refresh_index(max_metadata_files: int | None = None, **_kw: Any) -> dict[str, Any]:
    """Rebuild repo_overview.md and module_map.json under code_index_root().

    Bounded: at most max_metadata_files code.metadata calls (default from policy).
    Set max_metadata_files to 0 to skip metadata samples (maps still update).
    """
    from policy_loader import PolicyRepoIndex

    from local_agent_tools.repo_index import refresh_repo_index

    if max_metadata_files is None:
        cap = PolicyRepoIndex.default_max_metadata_files
    else:
        try:
            cap = int(max_metadata_files)
        except (TypeError, ValueError):
            cap = PolicyRepoIndex.default_max_metadata_files
    cap = max(0, min(cap, 200))

    try:
        info = await refresh_repo_index(cap)
        lines = [
            f"Repo index refreshed.",
            f"- Overview: `{info['overview_path']}`",
            f"- Map: `{info['map_path']}`",
            f"- UTC: {info['generated_at']}",
            f"- Metadata samples: {info['metadata_samples']}",
            f"- Indexed files: {info['total_indexed_files']}",
        ]
        return {
            "success": True,
            "result": "\n".join(lines),
            "error": None,
        }
    except Exception as ex:
        logger.exception("code.refresh_index failed")
        return {
            "success": False,
            "result": None,
            "error": str(ex),
        }


@register_tool("code.subsystem_overview", primary_arg="query")
async def subsystem_overview(query: str = "", **_kw: Any) -> dict[str, Any]:
    """Summarize a named subsystem (memory, pipeline, executor, …) using key file metadata."""
    from code_awareness import summarize_subsystem

    q = (query or "").strip()
    if not q:
        return {
            "success": False,
            "result": None,
            "error": "query is required (e.g. memory, pipeline, executor)",
        }
    return await summarize_subsystem(q)
