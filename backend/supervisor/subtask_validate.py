"""
Pre-flight validation of supervisor subtask worker_args.

Fails fast before execute_subtask so bad planner output does not burn retries.
Call after _inject_dependency_results so placeholders and LLM→write injection are applied.
"""

from __future__ import annotations

from schemas import SubTask


def validate_subtask_args(subtask: SubTask) -> str | None:
    """
    Return a user-visible error string if the subtask cannot run as configured,
    or None if validation passes.
    """
    w = subtask.worker
    args = subtask.worker_args or {}

    if w == "browser":
        url = (args.get("url") or "").strip()
        if not url:
            return "browser worker requires a non-empty 'url' in worker_args (https)"
        if not (url.startswith("http://") or url.startswith("https://")):
            return "browser worker 'url' must start with http:// or https://"
        action = (args.get("action") or "navigate").strip().lower()
        if action not in ("navigate", "extract"):
            return f"browser worker unknown action: {action!r} (use navigate or extract)"
        return None

    if w == "web":
        query = (args.get("query") or "").strip() or (subtask.description or "").strip()
        if not query:
            return "web worker requires non-empty 'query' in worker_args or description"
        return None

    if w == "terminal":
        command = (args.get("command") or "").strip()
        if not command:
            return "terminal worker requires non-empty 'command' in worker_args"
        return None

    if w == "filesystem":
        path = (args.get("path") or "").strip()
        if not path:
            return "filesystem worker requires 'path' in worker_args"
        action = (args.get("action") or "read").strip().lower()
        if action not in ("read", "write", "list"):
            return f"filesystem worker unknown action: {action!r}"
        return None

    if w == "llm":
        return None

    return f"unknown worker type: {w!r}"
