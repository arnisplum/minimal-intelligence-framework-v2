"""Tests for supervisor recoverable-failure classification."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from unittest.mock import patch

from schemas import SubTask
from policy_loader import PolicySupervisor
from supervisor.failure_recovery import classify_recoverable_failure


def _term(cmd: str, err: str) -> SubTask:
    return SubTask(
        id="t1",
        description="verify",
        worker="terminal",
        worker_args={"command": cmd},
        done_criteria="ok",
        error=err,
    )


@patch.object(PolicySupervisor, "recoverable_terminal_substrings", ("py_compile", "pytest", "ruff ", "mypy"))
@patch.object(PolicySupervisor, "recovery_replan_enabled", True)
def test_py_compile_in_command_recoverable():
    st = _term(
        "python -m py_compile /tmp/foo.py",
        'File "/tmp/foo.py", line 2\n    bad\n    ^\nSyntaxError: invalid syntax',
    )
    r = classify_recoverable_failure(st)
    assert r.recoverable is True
    assert "/tmp/foo.py" in r.inferred_paths or any("foo.py" in p for p in r.inferred_paths)
    assert r.verify_command and "py_compile" in r.verify_command


@patch.object(PolicySupervisor, "recoverable_terminal_substrings", ("py_compile", "pytest"))
@patch.object(PolicySupervisor, "recovery_replan_enabled", True)
def test_permission_denied_not_recoverable():
    st = _term(
        "python -m py_compile /x.py",
        "Permission denied",
    )
    r = classify_recoverable_failure(st)
    assert r.recoverable is False


@patch.object(PolicySupervisor, "recovery_replan_enabled", True)
def test_llm_worker_not_recoverable():
    st = SubTask(
        id="x",
        description="think",
        worker="llm",
        worker_args={},
        done_criteria="done",
        error="bad",
    )
    r = classify_recoverable_failure(st)
    assert r.recoverable is False


@patch.object(PolicySupervisor, "recovery_replan_enabled", False)
def test_disabled_policy():
    st = _term("python -m py_compile a.py", "SyntaxError")
    r = classify_recoverable_failure(st)
    assert r.recoverable is False
