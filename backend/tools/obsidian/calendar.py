"""
Obsidian calendar aggregation — collect tasks with dates from the vault
for AP UI and optional tool use.

Uses the same task line parsing as Tasks plugin / AP formatting.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from tool_router import register_tool
from tools.obsidian.formatting import parse_task
from tools.obsidian.vault import _get_config, _vault

DAILY_FILENAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")

# Hard cap: range length and files scanned (governance).
MAX_RANGE_DAYS = 120
MAX_EXTRA_FILES = 600


def _split_time_block(tb: str | None) -> tuple[str | None, str | None]:
    if not tb:
        return None, None
    tb = tb.strip()
    if "-" in tb:
        left, _, right = tb.partition("-")
        return left.strip() or None, right.strip() or None
    return tb, None


def _event_date_for_task(
    task: dict[str, Any],
    file_date: date | None,
    start: date,
    end: date,
) -> str | None:
    """Pick the calendar day for this task within [start, end]."""
    for key in ("due", "scheduled"):
        dstr = task.get("dates", {}).get(key)
        if not dstr:
            continue
        try:
            d = date.fromisoformat(dstr)
        except ValueError:
            continue
        if start <= d <= end:
            return d.isoformat()
    if file_date is not None and start <= file_date <= end:
        return file_date.isoformat()
    return None


def _task_to_event(
    task: dict[str, Any],
    event_day: str,
    source_rel: str,
) -> dict[str, Any]:
    ts, te = _split_time_block(task.get("time_block"))
    return {
        "date": event_day,
        "title": task.get("description") or "",
        "status": task.get("status", "todo"),
        "time_start": ts,
        "time_end": te,
        "time_block": task.get("time_block"),
        "tags": task.get("tags") or [],
        "source": source_rel,
        "reminder": task.get("reminder"),
        "raw": task.get("raw", ""),
    }


def collect_calendar_events(start: date, end: date) -> dict[str, Any]:
    """Scan vault for tasks that fall on days in [start, end]."""
    if end < start:
        return {"success": False, "error": "end before start", "events": [], "by_date": {}}

    span = (end - start).days + 1
    if span > MAX_RANGE_DAYS:
        return {
            "success": False,
            "error": f"Range too large (max {MAX_RANGE_DAYS} days)",
            "events": [],
            "by_date": {},
        }

    cfg = _get_config()
    vault_root = _vault("")
    daily_folder = cfg.get("daily_folder", "Daily")
    daily_path = vault_root / daily_folder

    seen: set[tuple[str, str, str]] = set()
    events: list[dict[str, Any]] = []

    def add_event(ev: dict[str, Any]) -> None:
        key = (ev["date"], ev.get("raw", ""), ev.get("source", ""))
        if key in seen:
            return
        seen.add(key)
        events.append(ev)

    # 1) Daily notes named YYYY-MM-DD.md
    if daily_path.is_dir():
        for p in sorted(daily_path.glob("*.md")):
            m = DAILY_FILENAME_RE.match(p.name)
            if not m:
                continue
            try:
                file_d = date.fromisoformat(m.group(1))
            except ValueError:
                continue
            rel = f"{daily_folder}/{p.name}"
            try:
                text = p.read_text(encoding="utf-8")
            except OSError:
                continue
            for line in text.splitlines():
                t = parse_task(line)
                if not t:
                    continue
                day = _event_date_for_task(t, file_d, start, end)
                if day:
                    add_event(_task_to_event(t, day, rel))

    # 2) Recurring + other markdown: task lines with due/scheduled in range
    extra = 0
    for md in sorted(vault_root.rglob("*.md")):
        if extra >= MAX_EXTRA_FILES:
            break
        parts = md.parts
        if ".obsidian" in parts:
            continue
        if "Templates" in parts:
            continue
        rel = str(md.relative_to(vault_root))
        if rel.startswith(f"{daily_folder}/") and DAILY_FILENAME_RE.search(md.name):
            continue

        extra += 1
        try:
            text = md.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            t = parse_task(line)
            if not t:
                continue
            day = _event_date_for_task(t, None, start, end)
            if day:
                add_event(_task_to_event(t, day, rel))

    events.sort(key=lambda e: (e["date"], e.get("time_start") or "99:99", e["title"]))

    by_date: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        by_date.setdefault(ev["date"], []).append(ev)

    return {
        "success": True,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "events": events,
        "by_date": by_date,
        "error": None,
    }


def calendar_month_bounds(d: date) -> tuple[date, date]:
    """First and last day of the calendar month containing ``d``."""
    first = d.replace(day=1)
    next_m = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    last = next_m - timedelta(days=1)
    return first, last


@register_tool("obsidian.read_calendar", primary_arg="start")
async def tool_read_calendar(
    start: str = "",
    end: str = "",
    **_kw: Any,
) -> dict[str, Any]:
    """Return tasks grouped by calendar day for a date range (YYYY-MM-DD).

    If start and end are omitted, uses the current calendar month.
    If only start is given, uses the whole month containing start.
    """
    try:
        today = date.today()
        if not start.strip():
            s, e = calendar_month_bounds(today)
        else:
            s = date.fromisoformat(start.strip())
            if not end.strip():
                s, e = calendar_month_bounds(s)
            else:
                e = date.fromisoformat(end.strip())
    except ValueError as exc:
        return {"success": False, "error": f"Invalid date: {exc}", "events": [], "by_date": {}}

    return collect_calendar_events(s, e)

