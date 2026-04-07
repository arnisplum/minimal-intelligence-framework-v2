"""
Classify supervisor subtask failures as recoverable (fix + re-verify) vs need full replan.

Recoverable: terminal steps whose command matches policy substrings and error is not a hard deny.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from schemas import SubTask


@dataclass
class RecoverableInfo:
    """Result of classifying a failed subtask."""

    recoverable: bool
    inferred_paths: list[str] = field(default_factory=list)
    """Absolute or project paths mentioned in error or command."""
    verify_command: str | None = None
    """Terminal command to re-run after fix (from failed step)."""


_FILE_LINE_RE = re.compile(r'File\s+"([^"]+)"', re.IGNORECASE)
_PY_COMPILE_RE = re.compile(
    r"py_compile\s+([^\s;|&]+)",
    re.IGNORECASE,
)


def _extract_paths_from_error(error: str) -> list[str]:
    if not error:
        return []
    return list(dict.fromkeys(_FILE_LINE_RE.findall(error)))


def _extract_path_from_command(command: str) -> list[str]:
    if not command:
        return []
    m = _PY_COMPILE_RE.search(command)
    if m:
        return [m.group(1).strip().strip('"').strip("'")]
    return []


def _error_blocks_recovery(error: str) -> bool:
    """Hard failures where retrying the same check is unlikely to help."""
    if not error:
        return False
    el = error.lower()
    needles = (
        "permission denied",
        "eacces",
        "operation not permitted",
        "disk full",
        "no space left",
        "connection refused",
        "network is unreachable",
    )
    return any(n in el for n in needles)


def classify_recoverable_failure(subtask: SubTask) -> RecoverableInfo:
    """
    Determine if failed_step should trigger recovery replan (fix + re-verify).

    Reads patterns and flags from PolicySupervisor.
    """
    from policy_loader import PolicySupervisor

    if not PolicySupervisor.recovery_replan_enabled:
        return RecoverableInfo(recoverable=False)

    if subtask.worker != "terminal":
        return RecoverableInfo(recoverable=False)

    err = (subtask.error or "").strip()
    if _error_blocks_recovery(err):
        return RecoverableInfo(recoverable=False)

    cmd = (subtask.worker_args or {}).get("command") or ""
    cmd_lower = cmd.lower()
    patterns = PolicySupervisor.recoverable_terminal_substrings
    if not any(p.lower() in cmd_lower for p in patterns):
        return RecoverableInfo(recoverable=False)

    paths = _extract_paths_from_error(err)
    paths.extend(_extract_path_from_command(cmd))
    # de-dup preserve order
    seen: set[str] = set()
    uniq = []
    for p in paths:
        if p and p not in seen:
            seen.add(p)
            uniq.append(p)

    return RecoverableInfo(
        recoverable=True,
        inferred_paths=uniq,
        verify_command=cmd.strip() if cmd.strip() else None,
    )
