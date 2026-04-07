"""
Obsidian note operations — daily notes section, quick capture to inbox,
and favorites collection management.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any

from tool_router import register_tool
from tools.obsidian.formatting import find_section, insert_in_section, resolve_date
from tools.obsidian.vault import _get_config, _vault, ensure_daily_note

logger = logging.getLogger(__name__)


@register_tool("obsidian.add_note", primary_arg="content")
async def tool_add_note(
    content: str = "",
    date: str = "",
    **_kw: Any,
) -> dict[str, Any]:
    """Append text to the Notes section of a daily note."""
    try:
        d = resolve_date(date or None)
        note_path = ensure_daily_note(d)

        file_content = note_path.read_text(encoding="utf-8")
        lines = file_content.splitlines()

        new_line = f"- {content.strip()}"

        try:
            new_lines = insert_in_section(lines, "Notes", new_line)
        except ValueError:
            lines.append("")
            lines.append("## 📝 Notes")
            lines.append(new_line)
            new_lines = lines

        note_path.write_text("\n".join(new_lines), encoding="utf-8")
        logger.info("Added note to %s", note_path.name)

        return {
            "success": True,
            "result": f"Note added to {note_path.name}",
            "error": None,
            "file": note_path.name,
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.quick_capture", primary_arg="content")
async def tool_quick_capture(
    content: str = "",
    title: str = "",
    reminder: str = "",
    **_kw: Any,
) -> dict[str, Any]:
    """Quick capture an idea to /Inbox/ with optional reminder."""
    try:
        cfg = _get_config()
        inbox_folder = cfg.get("inbox_folder", "Inbox")
        today = date.today().isoformat()

        if not title:
            words = content.strip().split()[:6]
            title = " ".join(words)
            if len(content.strip().split()) > 6:
                title += "..."

        filename = f"{today} - {title}.md"
        safe_filename = filename.replace("/", "-").replace("\\", "-")
        path = _vault(f"{inbox_folder}/{safe_filename}")
        path.parent.mkdir(parents=True, exist_ok=True)

        body = f"# {title}\n"
        if reminder:
            r = resolve_date(reminder)
            body += f"(@{r})\n"
        body += f"\n{content.strip()}\n"

        path.write_text(body, encoding="utf-8")
        logger.info("Quick capture: %s", path.name)

        return {
            "success": True,
            "result": f"Captured to Inbox: {path.name}" + (f" (reminder: {reminder})" if reminder else ""),
            "error": None,
            "file": str(path.relative_to(_vault(""))),
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.save_favorite", primary_arg="content")
async def tool_save_favorite(
    content: str = "",
    collection: str = "General",
    **_kw: Any,
) -> dict[str, Any]:
    """Add an item to a favorites collection in /Notes/Favorites/."""
    try:
        cfg = _get_config()
        notes_folder = cfg.get("notes_folder", "Notes")
        clean = collection.strip().replace("/", "-")
        path = _vault(f"{notes_folder}/Favorites/{clean}.md")
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            existing = path.read_text(encoding="utf-8")
            if content.strip() in existing:
                return {
                    "success": True,
                    "result": f"Already in {collection}",
                    "error": None,
                    "duplicate": True,
                }
            if not existing.endswith("\n"):
                existing += "\n"
            existing += f"- {content.strip()}\n"
        else:
            existing = f"# {collection}\n\n- {content.strip()}\n"

        path.write_text(existing, encoding="utf-8")
        logger.info("Saved favorite to %s: %.50s", collection, content)

        return {
            "success": True,
            "result": f"Saved to {collection}",
            "error": None,
            "file": str(path.relative_to(_vault(""))),
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}
