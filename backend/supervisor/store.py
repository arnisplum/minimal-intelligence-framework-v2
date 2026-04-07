"""
Plan Store — persists supervisor plans to disk.

Storage: ~/.ap/plans/supervisor/
    {plan_id}.json   — full plan with subtask statuses
    {plan_id}.log    — human-readable execution log

Plans survive server restarts. Users can resume interrupted plans.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from schemas import ExecutionPlan

logger = logging.getLogger(__name__)

_PLANS_DIR = Path.home() / ".ap" / "plans" / "supervisor"
_LOGS_DIR = _PLANS_DIR / "logs"


def _ensure_dirs() -> None:
    _PLANS_DIR.mkdir(parents=True, exist_ok=True)
    _LOGS_DIR.mkdir(parents=True, exist_ok=True)


def save_plan(plan: ExecutionPlan) -> str:
    """Persist a plan to disk. Returns the plan_id."""
    _ensure_dirs()
    plan.updated_at = datetime.now(timezone.utc).isoformat()
    path = _PLANS_DIR / f"{plan.plan_id}.json"
    path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    logger.info("Plan saved: %s → %s", plan.plan_id, path)
    return plan.plan_id


def load_plan(plan_id: str) -> ExecutionPlan | None:
    """Load a plan by ID. Returns None if not found."""
    _ensure_dirs()
    path = _PLANS_DIR / f"{plan_id}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return ExecutionPlan(**data)


def list_plans(status: str | None = None) -> list[dict[str, Any]]:
    """List all supervisor plans, optionally filtered by status."""
    _ensure_dirs()
    plans = []
    for f in sorted(_PLANS_DIR.glob("*.json"), reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if status is None or data.get("status") == status:
                plans.append({
                    "plan_id": data["plan_id"],
                    "status": data["status"],
                    "goal": data["goal"][:100],
                    "subtask_count": len(data.get("subtasks", [])),
                    "created_at": data.get("created_at", ""),
                })
        except (json.JSONDecodeError, KeyError):
            continue
    return plans


def delete_plan(plan_id: str) -> bool:
    """Delete a plan and its log from disk. Returns True if anything was removed."""
    _ensure_dirs()
    removed = False
    plan_path = _PLANS_DIR / f"{plan_id}.json"
    if plan_path.exists():
        plan_path.unlink()
        removed = True
    log_path = _LOGS_DIR / f"{plan_id}.log"
    if log_path.exists():
        log_path.unlink()
        removed = True
    if removed:
        logger.info("Plan deleted: %s", plan_id)
    return removed


def append_log(plan_id: str, entry: dict[str, Any]) -> None:
    """Append a log entry to the plan's execution log."""
    _ensure_dirs()
    log_path = _LOGS_DIR / f"{plan_id}.log"
    line = json.dumps(entry, default=str)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def get_log(plan_id: str) -> list[dict[str, Any]]:
    """Read all log entries for a plan."""
    log_path = _LOGS_DIR / f"{plan_id}.log"
    if not log_path.exists():
        return []
    entries = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entries.append(json.loads(line))
    return entries
