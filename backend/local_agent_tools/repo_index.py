"""
Build and read cached repo index files (overview markdown + module map JSON).

Writes under ``memory.mem_config.code_index_root()`` — default ``~/.ap/memory/code``,
or ``AP_CODE_INDEX_ROOT`` for dev. Uses ``code_awareness`` + optional ``code.metadata``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

OVERVIEW_FILENAME = "repo_overview.md"
MODULE_MAP_FILENAME = "module_map.json"


def resolve_index_root() -> Path:
    """Same priority as startup file index: ap_code_root → treesitter dir → ap_repo_root."""
    from config import settings
    from memory.mem_config import ap_repo_root

    raw = (settings.ap_code_root or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    ts = (settings.treesitter_mcp_project_dir or "").strip()
    if ts:
        return Path(ts).expanduser().resolve()
    return ap_repo_root().resolve()


def _git_one_line(repo: Path) -> str:
    try:
        r = subprocess.run(
            ["git", "-C", str(repo), "log", "-1", "--oneline"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _metadata_from_execute_result(tr: dict[str, Any]) -> dict[str, Any] | None:
    """Parse execute_tool result for code.metadata."""
    if not tr.get("success"):
        return None
    inner = tr.get("result")
    if not isinstance(inner, dict):
        return None
    if not inner.get("success"):
        return None
    payload = inner.get("result")
    if isinstance(payload, dict):
        return dict(payload)
    return None


async def refresh_repo_index(max_metadata_files: int) -> dict[str, Any]:
    """Rebuild ``repo_overview.md`` and ``module_map.json``. Bounded MCP calls."""
    from code_awareness import (
        build_file_index,
        get_file_index,
        map_backend_architecture,
        map_memory_architecture,
        subsystem_index_definitions,
    )
    from memory.mem_config import code_index_root
    from tool_executor import execute_tool

    root = resolve_index_root()
    build_file_index(str(root))

    out_dir = code_index_root()
    out_dir.mkdir(parents=True, exist_ok=True)

    back_doc, mem_doc = await asyncio.gather(
        map_backend_architecture(),
        map_memory_architecture(),
    )

    back_text = (back_doc.get("result") or "") if back_doc.get("success") else ""
    mem_text = (mem_doc.get("result") or "") if mem_doc.get("success") else ""

    subs = subsystem_index_definitions()
    idx = get_file_index()
    idx_set = set(idx)

    subsystems_out: dict[str, Any] = {}
    ordered_key_paths: list[str] = []
    seen_paths: set[str] = set()
    for name, info in subs.items():
        root_rel = info["root"]
        kf = list(info["key_files"])
        fc = len([f for f in idx if f.startswith(root_rel)])
        subsystems_out[name] = {
            "root": root_rel,
            "description": info["description"],
            "file_count": fc,
            "key_files": kf,
        }
        for p in kf:
            if p not in seen_paths:
                seen_paths.add(p)
                ordered_key_paths.append(p)

    cap = max(0, max_metadata_files)
    chosen = ordered_key_paths[:cap]

    meta_list: list[dict[str, Any]] = []
    for path in chosen:
        try:
            tr = await execute_tool("code.metadata", {"path": path})
            parsed = _metadata_from_execute_result(tr)
            if parsed:
                meta_list.append({"path": path, **parsed})
            else:
                meta_list.append({
                    "path": path,
                    "error": tr.get("error") or "metadata unavailable",
                })
        except Exception as ex:
            logger.debug("metadata skip %s: %s", path, ex)
            meta_list.append({"path": path, "error": str(ex)})

    iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    git_head = _git_one_line(root)

    module_map: dict[str, Any] = {
        "generated_at": iso,
        "project_root": str(root),
        "code_index_output_dir": str(out_dir),
        "git_head": git_head,
        "total_indexed_files": len(idx),
        "indexed_files_in_key_paths": sum(1 for p in ordered_key_paths if p in idx_set),
        "subsystems": subsystems_out,
        "key_file_metadata": meta_list,
    }

    map_path = out_dir / MODULE_MAP_FILENAME
    map_path.write_text(json.dumps(module_map, indent=2), encoding="utf-8")

    overview_lines = [
        "# AP repo overview (cached)",
        "",
        f"- **Generated (UTC):** {iso}",
        f"- **Index root:** `{root}`",
        f"- **Cache directory:** `{out_dir}`",
        f"- **Git:** {git_head or '_(not a git repo or unavailable)_'}",
        f"- **Indexed files:** {len(idx)}",
        "",
        back_text,
        "",
        "---",
        "",
        mem_text,
        "",
        "---",
        "",
        "## Key file metadata (sample)",
        "",
    ]
    if meta_list:
        for m in meta_list:
            path = m.get("path", "?")
            if "error" in m and len(m) <= 2:
                overview_lines.append(f"- `{path}` — _{m.get('error')}_")
            else:
                lang = m.get("language", m.get("lang", "?"))
                lines = m.get("lines", m.get("line_count", "?"))
                overview_lines.append(f"- `{path}` — {lines} lines, {lang}")
    else:
        overview_lines.append(
            "_(no metadata samples — tree-sitter offline, or max_metadata_files is 0)_",
        )

    overview_path = out_dir / OVERVIEW_FILENAME
    overview_path.write_text("\n".join(overview_lines), encoding="utf-8")

    return {
        "success": True,
        "overview_path": str(overview_path),
        "map_path": str(map_path),
        "generated_at": iso,
        "metadata_samples": len(meta_list),
        "total_indexed_files": len(idx),
    }


def index_files_exist() -> bool:
    from memory.mem_config import code_index_root

    base = code_index_root()
    return (base / OVERVIEW_FILENAME).is_file() and (base / MODULE_MAP_FILENAME).is_file()


def read_snapshot_text(detail: str) -> dict[str, Any]:
    """Load cached files; return text body or missing-index message."""
    from memory.mem_config import code_index_root
    from policy_loader import PolicyRepoIndex

    base = code_index_root()
    ov = base / OVERVIEW_FILENAME
    mj = base / MODULE_MAP_FILENAME

    if not ov.is_file() or not mj.is_file():
        return {
            "ok": False,
            "text": (
                "Repo index not found. Run **code.refresh_index** once (writes under "
                f"`{base}`), then call **code.repo_snapshot** again."
            ),
        }

    overview = ov.read_text(encoding="utf-8")
    map_raw = mj.read_text(encoding="utf-8")
    detail = (detail or "summary").strip().lower()

    if detail == "full":
        max_chars = PolicyRepoIndex.snapshot_full_max_chars
        parts = [
            "## repo_overview.md\n\n",
            overview[: max_chars // 2],
            "\n\n---\n\n## module_map.json\n\n",
            map_raw[: max_chars // 2],
        ]
        text = "".join(parts)
        if len(overview) + len(map_raw) > max_chars:
            text += "\n\n_(truncated to policy repo_index.snapshot_full_max_chars)_\n"
    else:
        max_chars = PolicyRepoIndex.snapshot_summary_max_chars
        head = overview[: max_chars]
        text = head
        if len(overview) > max_chars:
            text += f"\n\n_(overview truncated — use detail='full' for more, up to cap)_\n"
        try:
            data = json.loads(map_raw)
            subs = data.get("subsystems") or {}
            summary_bits = [
                f"- **Generated:** {data.get('generated_at', '?')}",
                f"- **Project root:** `{data.get('project_root', '?')}`",
                f"- **Files indexed:** {data.get('total_indexed_files', '?')}",
                "**Subsystems:** " + ", ".join(subs.keys()),
            ]
            text += "\n\n### module_map.json (summary)\n\n" + "\n".join(summary_bits)
        except json.JSONDecodeError:
            text += "\n\n_(module_map.json present but not valid JSON)_\n"

    return {"ok": True, "text": text}
