"""
Obsidian formatting helpers — task line formatting, section parsing,
template expansion, and task parsing.

No tool registrations here — pure utility functions used by the
obsidian tool modules.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any


TASK_RE = re.compile(
    r"^- \[(?P<status>.)\] (?P<rest>.+)$"
)

EMOJI_DATE_RE = re.compile(
    r"(?P<emoji>[📅⏳🛫➕✅❌])\s*(?P<date>\d{4}-\d{2}-\d{2})"
)
PRIORITY_RE = re.compile(r"[🔺⏫🔼🔽⏬]")
RECURRENCE_RE = re.compile(r"🔁\s+(?P<rule>.+?)(?=\s*[📅⏳🛫➕✅❌🔺⏫🔼🔽⏬#]|$)")
TAG_RE = re.compile(r"#\w[\w/]*")
TIME_BLOCK_RE = re.compile(r"\((\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?)\)")
REMINDER_RE = re.compile(r"\(@(\d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2})?)\)")

PRIORITY_MAP = {
    "highest": "🔺",
    "high": "⏫",
    "medium": "🔼",
    "low": "🔽",
    "lowest": "⏬",
}

STATUS_CHARS = {
    "todo": " ",
    "done": "x",
    "cancelled": "-",
    "in_progress": "/",
}


def resolve_date(date_str: str | None) -> str:
    """Resolve a date string to YYYY-MM-DD. None or empty → today."""
    if not date_str:
        return date.today().isoformat()
    low = date_str.lower().strip()
    if low == "today":
        return date.today().isoformat()
    if low == "tomorrow":
        return (date.today() + timedelta(days=1)).isoformat()
    return date_str


def format_task(
    description: str,
    due_date: str | None = None,
    time_block: str | None = None,
    reminder_time: str | None = None,
    tag: str | None = None,
    priority: str | None = None,
    recurrence: str | None = None,
    scheduled_date: str | None = None,
    start_date: str | None = None,
) -> str:
    """Build a correctly-formatted Obsidian task line.

    Field order:
        - [ ] Description (time-block) (@reminder) priority recurrence start scheduled due #tags
    """
    parts = [f"- [ ] {description}"]

    if time_block:
        t = time_block.strip()
        if not t.startswith("("):
            t = f"({t})"
        parts.append(t)

    if reminder_time:
        r_date = due_date or resolve_date(None)
        parts.append(f"(@{r_date} {reminder_time})")

    if priority and priority.lower() in PRIORITY_MAP:
        parts.append(PRIORITY_MAP[priority.lower()])

    if recurrence:
        rule = recurrence.strip()
        if not rule.startswith("every"):
            rule = f"every {rule}"
        parts.append(f"🔁 {rule}")

    if start_date:
        parts.append(f"🛫 {start_date}")

    if scheduled_date:
        parts.append(f"⏳ {scheduled_date}")

    if due_date:
        parts.append(f"📅 {due_date}")

    if tag:
        t = tag.strip()
        if not t.startswith("#"):
            t = f"#{t}"
        parts.append(t)

    return " ".join(parts)


def format_time_block(time_str: str, duration_minutes: int = 60) -> str:
    """Convert a simple time like '18:00' into a time range '(18:00-19:00)'."""
    try:
        start = datetime.strptime(time_str.strip(), "%H:%M")
        end = start + timedelta(minutes=duration_minutes)
        return f"({start.strftime('%H:%M')}-{end.strftime('%H:%M')})"
    except ValueError:
        return f"({time_str})"


def parse_task(line: str) -> dict[str, Any] | None:
    """Parse a task line into a structured dict. Returns None if not a task."""
    m = TASK_RE.match(line.strip())
    if not m:
        return None

    status_char = m.group("status")
    rest = m.group("rest")

    status = {" ": "todo", "x": "done", "-": "cancelled", "/": "in_progress"}.get(
        status_char, "todo"
    )

    dates: dict[str, str] = {}
    for dm in EMOJI_DATE_RE.finditer(rest):
        emoji = dm.group("emoji")
        dval = dm.group("date")
        key = {"📅": "due", "⏳": "scheduled", "🛫": "start",
               "➕": "created", "✅": "done", "❌": "cancelled"}.get(emoji, emoji)
        dates[key] = dval

    pm = PRIORITY_RE.search(rest)
    priority = None
    if pm:
        priority = {v: k for k, v in PRIORITY_MAP.items()}.get(pm.group(), None)

    rm = RECURRENCE_RE.search(rest)
    recurrence = rm.group("rule").strip() if rm else None

    tags = TAG_RE.findall(rest)

    tb = TIME_BLOCK_RE.search(rest)
    time_block = tb.group(1) if tb else None

    rem = REMINDER_RE.search(rest)
    reminder = rem.group(1) if rem else None

    desc = rest
    for pattern in [EMOJI_DATE_RE, PRIORITY_RE, RECURRENCE_RE, TAG_RE,
                    TIME_BLOCK_RE, REMINDER_RE]:
        desc = pattern.sub("", desc)
    desc = desc.strip()

    return {
        "raw": line.strip(),
        "status": status,
        "description": desc,
        "dates": dates,
        "priority": priority,
        "recurrence": recurrence,
        "tags": tags,
        "time_block": time_block,
        "reminder": reminder,
    }


def find_section(lines: list[str], heading: str) -> tuple[int, int]:
    """Find start (heading line) and end (next ## or EOF) of a section.

    Returns (start_idx, end_idx) where end_idx is exclusive.
    Raises ValueError if the heading is not found.
    """
    start = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## ") and heading.lower() in stripped.lower():
            start = i
            continue
        if start is not None and stripped.startswith("## "):
            return start, i
    if start is not None:
        return start, len(lines)
    raise ValueError(f"Section '{heading}' not found")


def insert_in_section(
    lines: list[str], heading: str, new_line: str
) -> list[str]:
    """Insert a line at the end of a section (before the next section or ---).

    Inserts before any trailing blank lines or --- separators.
    """
    start, end = find_section(lines, heading)

    insert_at = end
    while insert_at > start + 1:
        prev = lines[insert_at - 1].strip()
        if prev == "" or prev == "---":
            insert_at -= 1
        else:
            break

    result = lines[:insert_at] + [new_line + "\n"] + lines[insert_at:]
    return result


def expand_template(template: str, date_str: str) -> str:
    """Replace {{date}} placeholder in template with actual date."""
    return template.replace("{{date}}", date_str)


def check_duplicate(lines: list[str], description: str) -> bool:
    """Check if a task with a similar description already exists."""
    desc_lower = description.lower().strip()
    for line in lines:
        task = parse_task(line)
        if task and task["description"].lower().strip() == desc_lower:
            return True
    return False
