"""
Obsidian task operations — add, read, complete, cancel, move tasks.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any

from tool_router import register_tool
from tools.obsidian.formatting import (
    check_duplicate,
    find_section,
    format_task,
    format_time_block,
    insert_in_section,
    parse_task,
    resolve_date,
)
from tools.obsidian.vault import _get_config, _vault, ensure_daily_note

logger = logging.getLogger(__name__)

TAG_SECTION_MAP = {
    "arnis": "Arnis",
    "ap": "AP",
}


def _section_for_tag(tag: str) -> str:
    """Map a tag to the daily note section heading."""
    clean = tag.lstrip("#").lower()
    return TAG_SECTION_MAP.get(clean, "AP")


@register_tool("obsidian.add_task", primary_arg="task")
async def tool_add_task(
    task: str = "",
    date: str = "",
    time: str = "",
    tag: str = "AP",
    priority: str = "",
    section: str = "",
    **_kw: Any,
) -> dict[str, Any]:
    """Add a task to a daily note under the correct section."""
    try:
        d = resolve_date(date or None)
        note_path = ensure_daily_note(d)

        time_block = format_time_block(time) if time else None

        line = format_task(
            description=task,
            due_date=d,
            time_block=time_block,
            reminder_time=time if time else None,
            tag=tag,
            priority=priority or None,
        )

        content = note_path.read_text(encoding="utf-8")
        lines = content.splitlines(keepends=True)

        if check_duplicate([l.rstrip("\n") for l in lines], task):
            return {
                "success": True,
                "result": f"Task already exists: {task}",
                "error": None,
                "duplicate": True,
            }

        heading = _section_for_tag(section or tag)
        raw_lines = [l.rstrip("\n") for l in lines]

        try:
            new_lines = insert_in_section(raw_lines, heading, line)
        except ValueError:
            raw_lines.append("")
            raw_lines.append(line)
            new_lines = raw_lines

        note_path.write_text("\n".join(new_lines), encoding="utf-8")
        logger.info("Added task to %s: %s", note_path.name, line)

        return {
            "success": True,
            "result": f"Added: {line}",
            "error": None,
            "file": note_path.name,
            "task_line": line,
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.add_recurring", primary_arg="task")
async def tool_add_recurring(
    task: str = "",
    recurrence: str = "every day",
    time: str = "",
    tag: str = "AP",
    start_date: str = "",
    priority: str = "",
    **_kw: Any,
) -> dict[str, Any]:
    """Add a recurring task to /Tasks/Recurring.md."""
    try:
        cfg = _get_config()
        recurring_file = cfg.get("recurring_file", "Tasks/Recurring.md")
        path = _vault(recurring_file)

        time_block = format_time_block(time) if time else None
        d = resolve_date(start_date or None)

        line = format_task(
            description=task,
            due_date=d,
            time_block=time_block,
            reminder_time=time if time else None,
            tag=tag,
            priority=priority or None,
            recurrence=recurrence,
        )

        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            content = path.read_text(encoding="utf-8")
            lines = content.splitlines()
            if check_duplicate(lines, task):
                return {
                    "success": True,
                    "result": f"Recurring task already exists: {task}",
                    "error": None,
                    "duplicate": True,
                }
            if not content.endswith("\n"):
                content += "\n"
            content += line + "\n"
        else:
            content = f"# Recurring Tasks\n\n{line}\n"

        path.write_text(content, encoding="utf-8")
        logger.info("Added recurring task: %s", line)

        return {
            "success": True,
            "result": f"Added recurring: {line}",
            "error": None,
            "file": str(path.name),
            "task_line": line,
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.read_tasks", primary_arg="filter")
async def tool_read_tasks(filter: str = "today", **_kw: Any) -> dict[str, Any]:
    """Read tasks filtered by date, tag, or status."""
    try:
        cfg = _get_config()
        daily_folder = cfg.get("daily_folder", "Daily")
        filter_lower = filter.lower().strip()

        tasks: list[dict[str, Any]] = []

        if filter_lower in ("today", "tomorrow"):
            d = resolve_date(filter_lower)
            note = _vault(f"{daily_folder}/{d}.md")
            if note.exists():
                content = note.read_text(encoding="utf-8")
                for line in content.splitlines():
                    t = parse_task(line)
                    if t:
                        t["file"] = note.name
                        tasks.append(t)
        elif filter_lower.startswith("date:"):
            d = filter_lower.split(":", 1)[1].strip()
            note = _vault(f"{daily_folder}/{d}.md")
            if note.exists():
                content = note.read_text(encoding="utf-8")
                for line in content.splitlines():
                    t = parse_task(line)
                    if t:
                        t["file"] = note.name
                        tasks.append(t)
        elif filter_lower.startswith("tag:"):
            target_tag = filter_lower.split(":", 1)[1].strip()
            if not target_tag.startswith("#"):
                target_tag = f"#{target_tag}"
            vault = _vault("")
            for md in vault.rglob("*.md"):
                if ".obsidian" in md.parts or "Templates" in md.parts:
                    continue
                try:
                    content = md.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                for line in content.splitlines():
                    t = parse_task(line)
                    if t and target_tag.lower() in [tg.lower() for tg in t["tags"]]:
                        t["file"] = str(md.relative_to(vault))
                        tasks.append(t)
        elif filter_lower == "overdue":
            today_str = date.today().isoformat()
            vault = _vault("")
            for md in vault.rglob("*.md"):
                if ".obsidian" in md.parts or "Templates" in md.parts:
                    continue
                try:
                    content = md.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                for line in content.splitlines():
                    t = parse_task(line)
                    if t and t["status"] == "todo" and t["dates"].get("due", "") < today_str:
                        t["file"] = str(md.relative_to(vault))
                        tasks.append(t)
        elif filter_lower == "all":
            vault = _vault("")
            for md in vault.rglob("*.md"):
                if ".obsidian" in md.parts or "Templates" in md.parts:
                    continue
                try:
                    content = md.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                for line in content.splitlines():
                    t = parse_task(line)
                    if t:
                        t["file"] = str(md.relative_to(vault))
                        tasks.append(t)
        else:
            d = resolve_date(filter_lower)
            note = _vault(f"{daily_folder}/{d}.md")
            if note.exists():
                content = note.read_text(encoding="utf-8")
                for line in content.splitlines():
                    t = parse_task(line)
                    if t:
                        t["file"] = note.name
                        tasks.append(t)

        return {
            "success": True,
            "result": tasks,
            "error": None,
            "count": len(tasks),
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.complete_task", primary_arg="task")
async def tool_complete_task(
    task: str = "", date: str = "", **_kw: Any
) -> dict[str, Any]:
    """Mark a task as done [x] and append done date."""
    try:
        d = resolve_date(date or None)
        cfg = _get_config()
        daily_folder = cfg.get("daily_folder", "Daily")
        note = _vault(f"{daily_folder}/{d}.md")

        if not note.exists():
            return {"success": False, "result": None, "error": f"No daily note for {d}"}

        content = note.read_text(encoding="utf-8")
        lines = content.splitlines()
        task_lower = task.lower().strip()
        today_str = date.today().isoformat() if not isinstance(date, str) else resolve_date(None)

        for i, line in enumerate(lines):
            t = parse_task(line)
            if t and t["status"] == "todo" and task_lower in t["description"].lower():
                lines[i] = line.replace("- [ ]", "- [x]", 1)
                if "✅" not in lines[i]:
                    lines[i] = lines[i].rstrip() + f" ✅ {today_str}"
                note.write_text("\n".join(lines), encoding="utf-8")
                logger.info("Completed task in %s: %s", note.name, task)
                return {
                    "success": True,
                    "result": f"Completed: {task}",
                    "error": None,
                    "file": note.name,
                }

        return {"success": False, "result": None, "error": f"Task not found: {task}"}
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.cancel_task", primary_arg="task")
async def tool_cancel_task(
    task: str = "", date: str = "", **_kw: Any
) -> dict[str, Any]:
    """Mark a task as cancelled [-] and append cancelled date."""
    try:
        d = resolve_date(date or None)
        cfg = _get_config()
        daily_folder = cfg.get("daily_folder", "Daily")
        note = _vault(f"{daily_folder}/{d}.md")

        if not note.exists():
            return {"success": False, "result": None, "error": f"No daily note for {d}"}

        content = note.read_text(encoding="utf-8")
        lines = content.splitlines()
        task_lower = task.lower().strip()
        today_str = resolve_date(None)

        for i, line in enumerate(lines):
            t = parse_task(line)
            if t and t["status"] == "todo" and task_lower in t["description"].lower():
                lines[i] = line.replace("- [ ]", "- [-]", 1)
                if "❌" not in lines[i]:
                    lines[i] = lines[i].rstrip() + f" ❌ {today_str}"
                note.write_text("\n".join(lines), encoding="utf-8")
                logger.info("Cancelled task in %s: %s", note.name, task)
                return {
                    "success": True,
                    "result": f"Cancelled: {task}",
                    "error": None,
                    "file": note.name,
                }

        return {"success": False, "result": None, "error": f"Task not found: {task}"}
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}


@register_tool("obsidian.move_task", primary_arg="task")
async def tool_move_task(
    task: str = "",
    from_date: str = "",
    to_date: str = "",
    **_kw: Any,
) -> dict[str, Any]:
    """Move a task from one daily note to another."""
    try:
        src_date = resolve_date(from_date or None)
        dst_date = resolve_date(to_date or None)

        if src_date == dst_date:
            return {"success": False, "result": None, "error": "Source and destination dates are the same"}

        cfg = _get_config()
        daily_folder = cfg.get("daily_folder", "Daily")
        src_note = _vault(f"{daily_folder}/{src_date}.md")

        if not src_note.exists():
            return {"success": False, "result": None, "error": f"No daily note for {src_date}"}

        content = src_note.read_text(encoding="utf-8")
        lines = content.splitlines()
        task_lower = task.lower().strip()

        found_line = None
        found_idx = None
        for i, line in enumerate(lines):
            t = parse_task(line)
            if t and task_lower in t["description"].lower():
                found_line = line
                found_idx = i
                break

        if found_line is None:
            return {"success": False, "result": None, "error": f"Task not found in {src_date}: {task}"}

        del lines[found_idx]
        src_note.write_text("\n".join(lines), encoding="utf-8")

        dst_note = ensure_daily_note(dst_date)
        dst_content = dst_note.read_text(encoding="utf-8")
        dst_lines = dst_content.splitlines()

        t = parse_task(found_line)
        tag = t["tags"][0] if t and t["tags"] else "#AP"
        heading = _section_for_tag(tag)

        updated_line = found_line
        if t and t["dates"].get("due"):
            updated_line = updated_line.replace(t["dates"]["due"], dst_date)

        try:
            new_lines = insert_in_section(dst_lines, heading, updated_line.strip())
        except ValueError:
            dst_lines.append(updated_line.strip())
            new_lines = dst_lines

        dst_note.write_text("\n".join(new_lines), encoding="utf-8")
        logger.info("Moved task '%s' from %s to %s", task, src_date, dst_date)

        return {
            "success": True,
            "result": f"Moved '{task}' from {src_date} to {dst_date}",
            "error": None,
        }
    except Exception as e:
        return {"success": False, "result": None, "error": str(e)}
