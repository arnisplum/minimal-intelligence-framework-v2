"""
Obsidian list operations — rolling/persistent lists (shopping, packing, etc.).

Lists are simple markdown files with checkboxes in /Notes/Shopping/ or similar.
No dates, no Tasks plugin syntax — just plain checkboxes.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from tool_router import register_tool
from tools.obsidian.vault import _get_config, _vault

logger = logging.getLogger(__name__)


def _list_path(list_name: str) -> Path:
    """Resolve a list name to a vault path in /Notes/Shopping/."""
    cfg = _get_config()
    notes_folder = cfg.get("notes_folder", "Notes")
    clean = list_name.strip().replace("/", "-")
    return _vault(f"{notes_folder}/Shopping/{clean}.md")


@register_tool("obsidian.list_add", primary_arg="item")
async def tool_list_add(
    item: str = "",
    items: list[str] | None = None,
    list_name: str = "Shopping",
    **_kw: Any,
) -> dict[str, Any]:
    """Add item(s) to a named list."""
    try:
        path = _list_path(list_name)
        path.parent.mkdir(parents=True, exist_ok=True)

        all_items = []
        if item:
            all_items.append(item)
        if items:
            all_items.extend(items)

        if not all_items:
            return {"success": False, "result": None, "error": "No items provided"}

        if path.exists():
            content = path.read_text(encoding="utf-8")
            existing_lower = {
                line.strip().lstrip("- [ ] ").lstrip("- [x] ").lower()
                for line in content.splitlines()
                if line.strip().startswith("- [")
            }
        else:
            content = f"# {list_name}\n\n"
            existing_lower = set()

        added = []
        for it in all_items:
            if it.lower().strip() not in existing_lower:
                content += f"- [ ] {it.strip()}\n"
                added.append(it.strip())

        path.write_text(content, encoding="utf-8")
        logger.info("Added %d items to %s", len(added), list_name)

        total = sum(
            1 for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip().startswith("- [ ]")
        )

        return {
            "success": True,
            "result": f"Added {len(added)} item(s) to {list_name} ({total} unchecked total)",
            "error": None,
            "added": added,
            "total_unchecked": total,
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.list_read", primary_arg="list_name")
async def tool_list_read(list_name: str = "Shopping", **_kw: Any) -> dict[str, Any]:
    """Read a named list and return its items."""
    try:
        path = _list_path(list_name)
        if not path.exists():
            return {"success": True, "result": [], "error": None, "count": 0,
                    "message": f"List '{list_name}' doesn't exist yet"}

        content = path.read_text(encoding="utf-8")
        unchecked = []
        checked = []

        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("- [ ] "):
                unchecked.append(stripped[6:])
            elif stripped.startswith("- [x] "):
                checked.append(stripped[6:])

        return {
            "success": True,
            "result": {"unchecked": unchecked, "checked": checked},
            "error": None,
            "count": len(unchecked),
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.list_check", primary_arg="item")
async def tool_list_check(
    item: str = "",
    items: list[str] | None = None,
    list_name: str = "Shopping",
    remove: bool = True,
    **_kw: Any,
) -> dict[str, Any]:
    """Check off items from a list. If remove=True, delete the line entirely."""
    try:
        path = _list_path(list_name)
        if not path.exists():
            return {"success": False, "result": None, "error": f"List '{list_name}' not found"}

        all_items = []
        if item:
            all_items.append(item.lower().strip())
        if items:
            all_items.extend(i.lower().strip() for i in items)

        content = path.read_text(encoding="utf-8")
        lines = content.splitlines()
        checked_off = []
        new_lines = []

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("- [ ] "):
                item_text = stripped[6:].strip()
                if item_text.lower() in all_items:
                    checked_off.append(item_text)
                    if not remove:
                        new_lines.append(line.replace("- [ ]", "- [x]", 1))
                    continue
            new_lines.append(line)

        path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        remaining = sum(1 for l in new_lines if l.strip().startswith("- [ ]"))

        logger.info("Checked %d items from %s", len(checked_off), list_name)
        return {
            "success": True,
            "result": f"Checked off {len(checked_off)} item(s). {remaining} remaining.",
            "error": None,
            "checked": checked_off,
            "remaining": remaining,
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.list_create", primary_arg="list_name")
async def tool_list_create(
    list_name: str = "",
    items: list[str] | None = None,
    **_kw: Any,
) -> dict[str, Any]:
    """Create a new list, optionally populated with items."""
    try:
        if not list_name:
            return {"success": False, "result": None, "error": "list_name is required"}

        path = _list_path(list_name)
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            return {
                "success": True,
                "result": f"List '{list_name}' already exists",
                "error": None,
                "existed": True,
            }

        content = f"# {list_name}\n\n"
        if items:
            for it in items:
                content += f"- [ ] {it.strip()}\n"

        path.write_text(content, encoding="utf-8")
        logger.info("Created list: %s with %d items", list_name, len(items or []))

        return {
            "success": True,
            "result": f"Created list '{list_name}' with {len(items or [])} items",
            "error": None,
            "file": str(path.relative_to(_vault(""))),
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}
