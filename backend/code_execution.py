"""
Controlled Code Execution — Plan → Approve → Execute.

Responsibilities:
    1. PLAN PERSISTENCE — store/load plans as JSON
    2. APPROVAL GATE — only execute explicitly approved plans
    3. SAFE EXECUTION — validate, backup, apply changes
    4. EXECUTION LOGGING — record all file modifications

No automatic writes. Every execution requires:
    - a valid plan_id referencing a stored plan
    - explicit user approval

Storage: ~/.ap/plans/
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import settings
from llm_client import effective_decision_model, get_client
from code_awareness import resolve_file_path, get_file_index
from code_modification import generate_diff
from tool_executor import execute_tool

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Plan storage paths
# ---------------------------------------------------------------------------

PLANS_DIR = Path(os.environ.get("AP_PLANS_DIR", Path.home() / ".ap" / "plans"))
BACKUPS_DIR = PLANS_DIR / "backups"
LOGS_DIR = PLANS_DIR / "logs"


def _ensure_dirs() -> None:
    PLANS_DIR.mkdir(parents=True, exist_ok=True)
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# 1. Plan Persistence
# ---------------------------------------------------------------------------

def save_plan(
    task: str,
    plan_text: str,
    files_read: list[str],
    implementation_points: str = "",
) -> str:
    """Persist a generated plan and return its plan_id."""
    _ensure_dirs()
    plan_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]

    plan_data = {
        "plan_id": plan_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "pending",
        "task": task,
        "plan": plan_text,
        "files_read": files_read,
        "implementation_points": implementation_points,
        "diff": None,
        "execution_log": None,
    }

    plan_path = PLANS_DIR / f"{plan_id}.json"
    plan_path.write_text(json.dumps(plan_data, indent=2), encoding="utf-8")
    logger.info("Plan saved: %s → %s", plan_id, plan_path)
    return plan_id


def load_plan(plan_id: str) -> dict[str, Any] | None:
    """Load a plan by its ID. Returns None if not found."""
    _ensure_dirs()
    plan_path = PLANS_DIR / f"{plan_id}.json"
    if not plan_path.exists():
        return None
    return json.loads(plan_path.read_text(encoding="utf-8"))


def update_plan(plan_id: str, updates: dict[str, Any]) -> bool:
    """Update fields on an existing plan. Returns False if not found."""
    plan = load_plan(plan_id)
    if not plan:
        return False
    plan.update(updates)
    plan_path = PLANS_DIR / f"{plan_id}.json"
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return True


def list_plans(status: str | None = None) -> list[dict[str, Any]]:
    """List all stored plans, optionally filtered by status."""
    _ensure_dirs()
    plans = []
    for f in sorted(PLANS_DIR.glob("*.json"), reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if status is None or data.get("status") == status:
                plans.append({
                    "plan_id": data["plan_id"],
                    "status": data["status"],
                    "task": data["task"][:100],
                    "created_at": data["created_at"],
                })
        except (json.JSONDecodeError, KeyError):
            continue
    return plans


def find_latest_plan() -> dict[str, Any] | None:
    """Find the most recently created actionable plan (pending or approved)."""
    _ensure_dirs()
    candidates = sorted(PLANS_DIR.glob("*.json"), reverse=True)
    for f in candidates:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if data.get("status") in ("pending", "approved"):
                return data
        except (json.JSONDecodeError, KeyError):
            continue
    return None


# ---------------------------------------------------------------------------
# 2. Approval + Diff Generation
# ---------------------------------------------------------------------------

async def approve_plan(plan_id: str) -> dict[str, Any]:
    """Approve a plan and generate diffs for it.

    Changes plan status from 'pending' to 'approved'.
    Generates diffs using the existing diff generator.
    """
    plan = load_plan(plan_id)
    if not plan:
        return {"success": False, "error": f"Plan '{plan_id}' not found"}

    if plan["status"] not in ("pending", "approved"):
        return {"success": False, "error": f"Plan '{plan_id}' has status '{plan['status']}' — cannot approve"}

    diff_result = await generate_diff(
        task=plan["task"],
        plan=plan["plan"],
    )

    if not diff_result["success"]:
        return {"success": False, "error": f"Diff generation failed: {diff_result.get('error')}"}

    update_plan(plan_id, {
        "status": "approved",
        "diff": diff_result["diff"],
        "approved_at": datetime.now(timezone.utc).isoformat(),
    })

    return {
        "success": True,
        "plan_id": plan_id,
        "diff": diff_result["diff"],
        "files_analyzed": diff_result.get("files_analyzed", []),
    }


# ---------------------------------------------------------------------------
# 3. Safe Execution
# ---------------------------------------------------------------------------

async def execute_plan(plan_id: str) -> dict[str, Any]:
    """Execute an approved plan by applying its changes.

    Safety measures:
        1. Validates plan exists and is approved
        2. Validates all target files exist
        3. Creates backups before any modification
        4. Applies changes file by file
        5. Logs every action

    Returns execution log with per-file success/failure.
    """
    plan = load_plan(plan_id)
    if not plan:
        return {"success": False, "error": f"Plan '{plan_id}' not found"}

    if plan["status"] != "approved":
        return {
            "success": False,
            "error": f"Plan '{plan_id}' must be approved before execution (current status: '{plan['status']}')",
        }

    diff_text = plan.get("diff")
    if not diff_text:
        return {"success": False, "error": "Plan has no diff to apply"}

    file_changes = _parse_diff_files(diff_text)
    if not file_changes:
        return {"success": False, "error": "Could not parse any file changes from the diff"}

    execution_log: list[dict[str, Any]] = []
    project_root = settings.treesitter_mcp_project_dir

    all_success = True
    for file_path, change_info in file_changes.items():
        log_entry: dict[str, Any] = {
            "file": file_path,
            "action": change_info["action"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        try:
            resolution = resolve_file_path(file_path)
            resolved = resolution.get("resolved") or file_path
            abs_path = os.path.join(project_root, resolved)

            if change_info["action"] == "modify":
                if not os.path.exists(abs_path):
                    log_entry["success"] = False
                    log_entry["error"] = f"File does not exist: {abs_path}"
                    all_success = False
                    execution_log.append(log_entry)
                    continue

                _create_backup(plan_id, resolved, abs_path)
                log_entry["backup"] = True

                new_content = await _apply_diff_to_file(abs_path, diff_text, resolved)
                if new_content is not None:
                    with open(abs_path, "w", encoding="utf-8") as f:
                        f.write(new_content)
                    log_entry["success"] = True
                    log_entry["resolved_path"] = resolved
                else:
                    log_entry["success"] = False
                    log_entry["error"] = "LLM-based diff application failed"
                    all_success = False

            elif change_info["action"] == "create":
                parent = os.path.dirname(abs_path)
                os.makedirs(parent, exist_ok=True)
                with open(abs_path, "w", encoding="utf-8") as f:
                    f.write(change_info.get("content", ""))
                log_entry["success"] = True
                log_entry["resolved_path"] = resolved

            else:
                log_entry["success"] = False
                log_entry["error"] = f"Unknown action: {change_info['action']}"
                all_success = False

        except Exception as exc:
            log_entry["success"] = False
            log_entry["error"] = str(exc)
            all_success = False
            logger.exception("Error executing change for %s", file_path)

        execution_log.append(log_entry)

    update_plan(plan_id, {
        "status": "executed" if all_success else "partial",
        "execution_log": execution_log,
        "executed_at": datetime.now(timezone.utc).isoformat(),
    })

    _save_execution_log(plan_id, execution_log)

    return {
        "success": all_success,
        "plan_id": plan_id,
        "log": execution_log,
        "files_modified": [e["file"] for e in execution_log if e.get("success")],
        "files_failed": [e["file"] for e in execution_log if not e.get("success")],
    }


def _create_backup(plan_id: str, relative_path: str, abs_path: str) -> None:
    """Create a timestamped backup before modifying a file."""
    backup_dir = BACKUPS_DIR / plan_id
    backup_dir.mkdir(parents=True, exist_ok=True)

    safe_name = relative_path.replace("/", "__")
    backup_path = backup_dir / f"{safe_name}.bak"
    shutil.copy2(abs_path, backup_path)
    logger.info("Backup created: %s → %s", abs_path, backup_path)


async def _apply_diff_to_file(
    abs_path: str,
    full_diff: str,
    relative_path: str,
) -> str | None:
    """Use LLM to apply a diff to file contents.

    We use LLM-based application rather than raw patch because:
    - LLM-generated diffs may have imprecise line numbers
    - The LLM can reason about intent even if the diff is slightly off
    """
    with open(abs_path, "r", encoding="utf-8") as f:
        current_content = f.read()

    client = _build_llm_client()
    try:
        response = await client.chat.completions.create(
            model=effective_decision_model(),
            temperature=0.0,
            messages=[
                {"role": "system", "content": _APPLY_DIFF_PROMPT},
                {"role": "user", "content": (
                    f"## File: {relative_path}\n\n"
                    f"## Current content\n```\n{current_content}\n```\n\n"
                    f"## Diff to apply\n```diff\n{full_diff}\n```\n\n"
                    "Output ONLY the complete updated file content. No explanation."
                )},
            ],
        )
        result = response.choices[0].message.content or ""
        if result.startswith("```"):
            lines = result.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            result = "\n".join(lines)
        return result
    except Exception:
        logger.exception("Failed to apply diff to %s", relative_path)
        return None


_APPLY_DIFF_PROMPT = """\
You are a precise code editor. Given a file's current content and a unified diff,
produce the complete updated file content with the diff applied.

Rules:
- Apply ONLY the changes shown in the diff for the specified file.
- Preserve all existing code that is not mentioned in the diff.
- Maintain exact indentation, whitespace, and line endings.
- If the diff references lines that don't exactly match, use your understanding
  of the intent to apply the change correctly.
- Output ONLY the file content. No markdown fences, no explanations, no commentary."""


def _build_llm_client():
    return get_client()


# ---------------------------------------------------------------------------
# 4. Diff Parsing
# ---------------------------------------------------------------------------

def _parse_diff_files(diff_text: str) -> dict[str, dict[str, Any]]:
    """Extract file paths and actions from a unified diff."""
    files: dict[str, dict[str, Any]] = {}
    current_file = None

    for line in diff_text.split("\n"):
        if line.startswith("+++ b/"):
            path = line[6:].strip()
            current_file = path
            files[path] = {"action": "modify", "hunks": []}
        elif line.startswith("--- /dev/null"):
            pass
        elif line.startswith("+++ ") and "b/" in line:
            path = line.split("b/", 1)[1].strip()
            current_file = path
            if path not in files:
                files[path] = {"action": "create", "content": ""}

    if not files:
        file_index = get_file_index()
        for f in file_index:
            if f in diff_text:
                files[f] = {"action": "modify", "hunks": []}

    return files


# ---------------------------------------------------------------------------
# 5. Execution Logging
# ---------------------------------------------------------------------------

def _save_execution_log(plan_id: str, log_entries: list[dict[str, Any]]) -> None:
    """Persist execution log to a separate file for easy inspection."""
    _ensure_dirs()
    log_path = LOGS_DIR / f"{plan_id}.log.json"
    log_data = {
        "plan_id": plan_id,
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "entries": log_entries,
        "summary": {
            "total": len(log_entries),
            "success": sum(1 for e in log_entries if e.get("success")),
            "failed": sum(1 for e in log_entries if not e.get("success")),
        },
    }
    log_path.write_text(json.dumps(log_data, indent=2), encoding="utf-8")
    logger.info("Execution log saved: %s", log_path)


def get_execution_log(plan_id: str) -> dict[str, Any] | None:
    """Retrieve execution log for a plan."""
    log_path = LOGS_DIR / f"{plan_id}.log.json"
    if not log_path.exists():
        return None
    return json.loads(log_path.read_text(encoding="utf-8"))
