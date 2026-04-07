"""
Tests for discovery checkpoint — planner prompt + post-discovery replan.

Tests _is_discovery_step() classification, checkpoint_discovery() in
supervisor/planner.py, and _try_discovery_checkpoint() in supervisor/loop.py.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from schemas import ExecutionPlan, SubTask


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_discovery_plan() -> ExecutionPlan:
    """Plan with discovery steps followed by implementation steps."""
    return ExecutionPlan(
        plan_id="test-disc-001",
        goal="Build a React landing page",
        why="User requested",
        done="App builds successfully",
        project_dir="/home/test/myapp",
        stack="React, TypeScript",
        subtasks=[
            SubTask(
                id="step_1", description="List target directory",
                worker="filesystem", worker_args={"action": "list", "path": "/home/test/myapp"},
                done_criteria="Directory contents listed", status="passed",
                result="Directory does not exist yet: /home/test/myapp",
            ),
            SubTask(
                id="step_2", description="Read package.json",
                worker="filesystem", worker_args={"action": "read", "path": "/home/test/myapp/package.json"},
                done_criteria="package.json read", status="passed",
                result="Path does not exist or is not readable: /home/test/myapp/package.json",
            ),
            SubTask(
                id="step_3", description="Generate App.tsx code",
                worker="llm", worker_args={"prompt": "Write React App.tsx"},
                done_criteria="Code generated", status="pending", depends_on=["step_1", "step_2"],
            ),
            SubTask(
                id="step_4", description="Write App.tsx",
                worker="filesystem", worker_args={"action": "write", "path": "/home/test/myapp/src/App.tsx"},
                done_criteria="File written", status="pending", depends_on=["step_3"],
            ),
            SubTask(
                id="step_5", description="Build project",
                worker="terminal", worker_args={"command": "npm run build", "working_dir": "/home/test/myapp"},
                done_criteria="Build succeeds", status="pending", depends_on=["step_4"],
            ),
        ],
        status="active",
    )


def _mock_checkpoint_response(action: str, subtasks: list[dict] | None = None, reason: str = "") -> MagicMock:
    data: dict = {"action": action}
    if reason:
        data["reason"] = reason
    if subtasks is not None:
        data["subtasks"] = subtasks
    msg = MagicMock()
    msg.content = json.dumps(data)
    choice = MagicMock()
    choice.message = msg
    response = MagicMock()
    response.choices = [choice]
    response.usage = MagicMock(prompt_tokens=150, completion_tokens=80, total_tokens=230)
    return response


# ---------------------------------------------------------------------------
# _is_discovery_step tests
# ---------------------------------------------------------------------------

class TestIsDiscoveryStep:
    def test_filesystem_read_is_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="Read file", worker="filesystem",
                     worker_args={"action": "read", "path": "/tmp/x"}, done_criteria="ok")
        assert _is_discovery_step(st) is True

    def test_filesystem_list_is_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="List dir", worker="filesystem",
                     worker_args={"action": "list", "path": "/tmp"}, done_criteria="ok")
        assert _is_discovery_step(st) is True

    def test_filesystem_write_is_not_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="Write file", worker="filesystem",
                     worker_args={"action": "write", "path": "/tmp/x", "content": "hi"},
                     done_criteria="ok")
        assert _is_discovery_step(st) is False

    def test_terminal_ls_is_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="List dir", worker="terminal",
                     worker_args={"command": "ls -la /tmp"}, done_criteria="ok")
        assert _is_discovery_step(st) is True

    def test_terminal_cat_is_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="Read file", worker="terminal",
                     worker_args={"command": "cat /tmp/file.txt"}, done_criteria="ok")
        assert _is_discovery_step(st) is True

    def test_terminal_npm_install_is_not_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="Install deps", worker="terminal",
                     worker_args={"command": "npm install"}, done_criteria="ok")
        assert _is_discovery_step(st) is False

    def test_terminal_mkdir_is_not_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="Create dir", worker="terminal",
                     worker_args={"command": "mkdir -p /tmp/new"}, done_criteria="ok")
        assert _is_discovery_step(st) is False

    def test_terminal_build_is_not_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="Build project", worker="terminal",
                     worker_args={"command": "npm run build"}, done_criteria="ok")
        assert _is_discovery_step(st) is False

    def test_llm_worker_is_not_discovery(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="Generate code", worker="llm",
                     worker_args={"prompt": "Write code"}, done_criteria="ok")
        assert _is_discovery_step(st) is False

    def test_terminal_empty_command(self):
        from supervisor.loop import _is_discovery_step
        st = SubTask(id="s1", description="Nothing", worker="terminal",
                     worker_args={"command": ""}, done_criteria="ok")
        assert _is_discovery_step(st) is False


# ---------------------------------------------------------------------------
# checkpoint_discovery tests
# ---------------------------------------------------------------------------

class TestCheckpointDiscovery:
    @pytest.mark.asyncio
    async def test_continue_when_plan_valid(self):
        plan = _make_discovery_plan()
        discovery_results = [
            {"id": "step_1", "description": "List dir", "result": "node_modules/ src/ package.json"},
            {"id": "step_2", "description": "Read pkg", "result": '{"name": "myapp"}'},
        ]
        remaining = [st for st in plan.subtasks if st.status == "pending"]

        mock_resp = _mock_checkpoint_response("continue")
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

        with patch("supervisor.planner._build_planner_client", return_value=mock_client):
            from supervisor.planner import checkpoint_discovery
            result = await checkpoint_discovery(plan, discovery_results, remaining)

        assert result is None

    @pytest.mark.asyncio
    async def test_replan_when_directory_missing(self):
        plan = _make_discovery_plan()
        discovery_results = [
            {"id": "step_1", "description": "List dir",
             "result": "Directory does not exist yet: /home/test/myapp"},
            {"id": "step_2", "description": "Read pkg",
             "result": "Path does not exist or is not readable"},
        ]
        remaining = [st for st in plan.subtasks if st.status == "pending"]

        new_steps = [
            {"id": "cp_1", "description": "Scaffold React app",
             "worker": "terminal", "worker_args": {"command": "npm create vite@latest myapp"},
             "done_criteria": "Project scaffolded", "depends_on": []},
            {"id": "cp_2", "description": "Install deps",
             "worker": "terminal", "worker_args": {"command": "npm install"},
             "done_criteria": "Deps installed", "depends_on": ["cp_1"]},
        ]
        mock_resp = _mock_checkpoint_response("replan", new_steps, "Directory does not exist")
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

        with patch("supervisor.planner._build_planner_client", return_value=mock_client):
            from supervisor.planner import checkpoint_discovery
            result = await checkpoint_discovery(plan, discovery_results, remaining)

        assert result is not None
        assert len(result) == 2
        assert result[0].id == "cp_1"
        assert result[0].worker == "terminal"

    @pytest.mark.asyncio
    async def test_replan_with_empty_subtasks_returns_none(self):
        plan = _make_discovery_plan()
        discovery_results = [{"id": "step_1", "description": "x", "result": "missing"}]
        remaining = [st for st in plan.subtasks if st.status == "pending"]

        mock_resp = _mock_checkpoint_response("replan", [], "Cannot proceed")
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

        with patch("supervisor.planner._build_planner_client", return_value=mock_client):
            from supervisor.planner import checkpoint_discovery
            result = await checkpoint_discovery(plan, discovery_results, remaining)

        assert result is None

    @pytest.mark.asyncio
    async def test_records_tracker(self):
        plan = _make_discovery_plan()
        discovery_results = [{"id": "step_1", "description": "x", "result": "ok"}]
        remaining = [st for st in plan.subtasks if st.status == "pending"]

        mock_resp = _mock_checkpoint_response("continue")
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

        from token_tracker import TokenTracker
        tracker = TokenTracker()

        with patch("supervisor.planner._build_planner_client", return_value=mock_client):
            from supervisor.planner import checkpoint_discovery
            await checkpoint_discovery(plan, discovery_results, remaining, tracker=tracker)

        assert tracker.call_count == 1
        assert tracker.per_call[0]["label"] == "discovery_checkpoint"


# ---------------------------------------------------------------------------
# _try_discovery_checkpoint tests
# ---------------------------------------------------------------------------

class TestTryDiscoveryCheckpoint:
    @pytest.mark.asyncio
    async def test_replaces_pending_steps(self):
        plan = _make_discovery_plan()
        step_logs: list[dict] = []

        new_steps = [
            SubTask(id="cp_1", description="Scaffold", worker="terminal",
                    done_criteria="Done", depends_on=[]),
        ]

        policy = MagicMock()
        policy.discovery_checkpoint = True
        policy.max_replans_checkpoint = 2

        discovery_findings = [
            {"id": "step_1", "description": "List dir",
             "result": "Directory does not exist yet"},
        ]

        with patch("supervisor.loop.checkpoint_discovery", new_callable=AsyncMock) as mock_cp, \
             patch("supervisor.loop.save_plan"), \
             patch("supervisor.loop.emit_plan_status"), \
             patch("supervisor.loop.append_log"):
            mock_cp.return_value = new_steps
            from supervisor.loop import _try_discovery_checkpoint
            result, next_ck = await _try_discovery_checkpoint(
                plan, discovery_findings, step_logs, 0, policy,
            )

        assert result is True
        assert next_ck == 1
        pending = [st for st in plan.subtasks if st.status == "pending"]
        assert len(pending) == 1
        assert pending[0].id == "cp_1"

    @pytest.mark.asyncio
    async def test_disabled_by_policy(self):
        plan = _make_discovery_plan()
        step_logs: list[dict] = []

        policy = MagicMock()
        policy.discovery_checkpoint = False
        policy.max_replans_checkpoint = 2

        from supervisor.loop import _try_discovery_checkpoint
        result, next_ck = await _try_discovery_checkpoint(
            plan, [{"id": "s1", "result": "x"}], step_logs, 0, policy,
        )
        assert result is False
        assert next_ck == 0

    @pytest.mark.asyncio
    async def test_budget_exhausted(self):
        plan = _make_discovery_plan()
        step_logs: list[dict] = []

        policy = MagicMock()
        policy.discovery_checkpoint = True
        policy.max_replans_checkpoint = 2

        from supervisor.loop import _try_discovery_checkpoint
        result, next_ck = await _try_discovery_checkpoint(
            plan, [{"id": "s1", "result": "x"}], step_logs, 2, policy,
        )
        assert result is False
        assert next_ck == 2

    @pytest.mark.asyncio
    async def test_continue_returns_false(self):
        plan = _make_discovery_plan()
        step_logs: list[dict] = []

        policy = MagicMock()
        policy.discovery_checkpoint = True
        policy.max_replans_checkpoint = 2

        with patch("supervisor.loop.checkpoint_discovery", new_callable=AsyncMock) as mock_cp:
            mock_cp.return_value = None
            from supervisor.loop import _try_discovery_checkpoint
            result, next_ck = await _try_discovery_checkpoint(
                plan, [{"id": "s1", "result": "x"}], step_logs, 0, policy,
            )

        assert result is False
        assert next_ck == 0

    @pytest.mark.asyncio
    async def test_exception_returns_false(self):
        plan = _make_discovery_plan()
        step_logs: list[dict] = []

        policy = MagicMock()
        policy.discovery_checkpoint = True
        policy.max_replans_checkpoint = 2

        with patch("supervisor.loop.checkpoint_discovery", new_callable=AsyncMock) as mock_cp:
            mock_cp.side_effect = RuntimeError("LLM timeout")
            from supervisor.loop import _try_discovery_checkpoint
            result, next_ck = await _try_discovery_checkpoint(
                plan, [{"id": "s1", "result": "x"}], step_logs, 0, policy,
            )

        assert result is False
        assert next_ck == 0


# ---------------------------------------------------------------------------
# _peek_next_pending tests
# ---------------------------------------------------------------------------

class TestPeekNextPending:
    def test_returns_first_pending(self):
        from supervisor.loop import _peek_next_pending
        plan = _make_discovery_plan()
        nxt = _peek_next_pending(plan)
        assert nxt is not None
        assert nxt.id == "step_3"

    def test_returns_none_when_all_done(self):
        from supervisor.loop import _peek_next_pending
        plan = _make_discovery_plan()
        for st in plan.subtasks:
            st.status = "passed"
        assert _peek_next_pending(plan) is None
