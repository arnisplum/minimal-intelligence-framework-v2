"""
Obsidian vault operations — file reading, folder listing, search,
and daily note creation from template.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any

from tool_router import register_tool
from tools.obsidian.formatting import expand_template, resolve_date

logger = logging.getLogger(__name__)


def _get_config() -> dict[str, Any]:
    """Load obsidian config from policy.json at call time."""
    from policy_loader import _policy
    return _policy.get("obsidian", {})


def _vault_path() -> Path:
    cfg = _get_config()
    raw = cfg.get("vault_path", "")
    if not raw:
        raise RuntimeError("obsidian.vault_path not set in policy.json")
    return Path(raw)


def _vault(relative: str) -> Path:
    return _vault_path() / relative


def ensure_daily_note(date_str: str | None = None) -> Path:
    """Create a daily note from template if it doesn't exist. Returns the path."""
    cfg = _get_config()
    d = resolve_date(date_str)
    daily_folder = cfg.get("daily_folder", "Daily")
    template_path = cfg.get("template_path", "Templates/Daily Template.md")

    note_path = _vault(f"{daily_folder}/{d}.md")

    if note_path.exists():
        return note_path

    tmpl_path = _vault(template_path)
    if tmpl_path.exists():
        template = tmpl_path.read_text(encoding="utf-8")
        content = expand_template(template, d)
    else:
        content = f"# Daily Briefing — {d}\n\n## 🧍 Arnis\n- [ ] \n\n## 🤖 AP\n- [ ] \n\n## 📝 Notes\n- \n"

    note_path.parent.mkdir(parents=True, exist_ok=True)
    note_path.write_text(content, encoding="utf-8")
    logger.info("Created daily note: %s", note_path)
    return note_path


@register_tool("obsidian.ensure_daily", primary_arg="date")
async def tool_ensure_daily(date: str = "", **_kw: Any) -> dict[str, Any]:
    """Create today's (or specified date's) daily note from template if missing."""
    try:
        d = resolve_date(date or None)
        path = ensure_daily_note(d)
        existed = path.stat().st_size > 0
        return {
            "success": True,
            "result": f"Daily note ready: {path.name}",
            "error": None,
            "path": str(path),
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.read_file", primary_arg="path")
async def tool_read_file(path: str = "", **_kw: Any) -> dict[str, Any]:
    """Read any file from the Obsidian vault."""
    try:
        full = _vault(path)
        if not full.exists():
            return {"success": False, "result": None, "error": f"File not found: {path}"}
        if not full.is_file():
            return {"success": False, "result": None, "error": f"Not a file: {path}"}
        content = full.read_text(encoding="utf-8")
        return {"success": True, "result": content, "error": None}
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.list_folder", primary_arg="folder")
async def tool_list_folder(folder: str = "", **_kw: Any) -> dict[str, Any]:
    """List files and folders in a vault directory."""
    try:
        target = _vault(folder) if folder else _vault_path()
        if not target.exists():
            return {"success": False, "result": None, "error": f"Folder not found: {folder}"}

        entries = []
        for p in sorted(target.iterdir()):
            if p.name.startswith("."):
                continue
            entries.append({
                "name": p.name,
                "type": "folder" if p.is_dir() else "file",
                "size": p.stat().st_size if p.is_file() else None,
            })
        return {"success": True, "result": entries, "error": None}
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.search", primary_arg="query")
async def tool_search(query: str = "", **_kw: Any) -> dict[str, Any]:
    """Full-text search across vault markdown files."""
    try:
        vault = _vault_path()
        query_lower = query.lower()
        matches = []

        for md_file in vault.rglob("*.md"):
            if ".obsidian" in md_file.parts:
                continue
            try:
                content = md_file.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue

            for i, line in enumerate(content.splitlines(), 1):
                if query_lower in line.lower():
                    rel = md_file.relative_to(vault)
                    matches.append({
                        "file": str(rel),
                        "line": i,
                        "content": line.strip(),
                    })

        return {
            "success": True,
            "result": matches[:50],
            "error": None,
            "total_matches": len(matches),
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}
