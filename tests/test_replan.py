"""
Tests for Phase 8E — Adaptive Re-planning.

Tests the replan() function in supervisor/planner.py and the _try_replan()
integration in supervisor/loop.py.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from schemas import ExecutionPlan, SubTask


def _make_plan(subtasks: list[SubTask] | None = None) -> ExecutionPlan:
    return ExecutionPlan(
        plan_id="test-plan-001",
        goal="Build a hello world app",
        why="Testing replanning",
        done="App prints hello world",
        subtasks=subtasks or [
            SubTask(id="step_1", description="Write code", worker="llm",
                    done_criteria="Code generated", status="passed", result="print('hello')"),
            SubTask(id="step_2", description="Run tests", worker="terminal",
                    done_criteria="Tests pass", status="failed",
                    error="Command failed: exit code 1", depends_on=["step_1"]),
            SubTask(id="step_3", description="Deploy", worker="terminal",
                    done_criteria="Deployed", status="pending", depends_on=["step_2"]),
        ],
        status="active",
    )


def _mock_replan_response(new_subtasks_json: list[dict]) -> MagicMock:
    """Build a mock OpenAI response for replan()."""
    content = json.dumps({"subtasks": new_subtasks_json, "reason": "Taking a different approach"})
    msg = MagicMock()
    msg.content = content
    choice = MagicMock()
    choice.message = msg
    response = MagicMock()
    response.choices = [choice]
    response.usage = MagicMock(prompt_tokens=200, completion_tokens=100, total_tokens=300)
    return response


class TestReplanFunction:
    @pytest.mark.asyncio
    async def test_replan_returns_new_subtasks(self):
        plan = _make_plan()
        failed = plan.subtasks[1]

        new_steps = [
            {"id": "replan_1", "description": "Run tests differently",
             "worker": "terminal", "done_criteria": "Tests pass", "depends_on": ["step_1"]},
        ]
        mock_resp = _mock_replan_response(new_steps)
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

        with patch("supervisor.planner._build_planner_client", return_value=mock_client):
            from supervisor.planner import replan
            result = await replan(
                plan=plan,
                failed_step=failed,
                completed_results=[{"id": "step_1", "description": "Write code", "result": "print('hello')"}],
                error_reason="Command failed: exit code 1",
            )

        assert len(result) == 1
        assert result[0].id == "replan_1"
        assert result[0].worker == "terminal"

    @pytest.mark.asyncio
    async def test_replan_empty_on_impossible(self):
        plan = _make_plan()
        failed = plan.subtasks[1]

        mock_resp = _mock_replan_response([])
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

        with patch("supervisor.planner._build_planner_client", return_value=mock_client):
            from supervisor.planner import replan
            result = await replan(
                plan=plan,
                failed_step=failed,
                completed_results=[],
                error_reason="Impossible",
            )

        assert result == []

    @pytest.mark.asyncio
    async def test_replan_records_tracker(self):
        plan = _make_plan()
        failed = plan.subtasks[1]

        new_steps = [
            {"id": "replan_1", "description": "Retry", "worker": "llm", "done_criteria": "Done"},
        ]
        mock_resp = _mock_replan_response(new_steps)
        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

        from token_tracker import TokenTracker
        tracker = TokenTracker()

        with patch("supervisor.planner._build_planner_client", return_value=mock_client):
            from supervisor.planner import replan
            await replan(
                plan=plan,
                failed_step=failed,
                completed_results=[],
                error_reason="Error",
                tracker=tracker,
            )

        assert tracker.call_count == 1
        assert tracker.per_call[0]["label"] == "planner_replan"


class TestTryReplan:
    @pytest.mark.asyncio
    async def test_try_replan_success(self):
        plan = _make_plan()
        failed = plan.subtasks[1]
        step_logs: list[dict] = []

        new_steps = [
            SubTask(id="replan_1", description="Alternative test",
                    worker="terminal", done_criteria="Pass", depends_on=["step_1"]),
        ]

        policy = MagicMock()
        policy.replan_on_failure = True
        policy.max_replans_on_failure = 2

        with patch("supervisor.loop.replan", new_callable=AsyncMock) as mock_replan, \
             patch("supervisor.loop.replan_recovery", new_callable=AsyncMock) as mock_rec, \
             patch("supervisor.loop.save_plan"), \
             patch("supervisor.loop.emit_plan_status"):
            mock_replan.return_value = new_steps
            mock_rec.return_value = []
            from supervisor.loop import _try_replan
            result = await _try_replan(plan, failed, step_logs, 0, policy)

        assert result is True
        pending = [st for st in plan.subtasks if st.status == "pending"]
        assert len(pending) == 1
        assert pending[0].id == "replan_1"

    @pytest.mark.asyncio
    async def test_try_replan_disabled(self):
        plan = _make_plan()
        failed = plan.subtasks[1]
        step_logs: list[dict] = []

        policy = MagicMock()
        policy.replan_on_failure = False

        from supervisor.loop import _try_replan
        result = await _try_replan(plan, failed, step_logs, 0, policy)
        assert result is False

    @pytest.mark.asyncio
    async def test_try_replan_budget_exhausted(self):
        plan = _make_plan()
        failed = plan.subtasks[1]
        step_logs: list[dict] = []

        policy = MagicMock()
        policy.replan_on_failure = True
        policy.max_replans_on_failure = 2

        from supervisor.loop import _try_replan
        result = await _try_replan(plan, failed, step_logs, 2, policy)
        assert result is False

    @pytest.mark.asyncio
    async def test_try_replan_empty_returns_false(self):
        plan = _make_plan()
        failed = plan.subtasks[1]
        step_logs: list[dict] = []

        policy = MagicMock()
        policy.replan_on_failure = True
        policy.max_replans_on_failure = 2

        with patch("supervisor.loop.replan", new_callable=AsyncMock) as mock_replan, \
             patch("supervisor.loop.replan_recovery", new_callable=AsyncMock) as mock_rec, \
             patch("supervisor.loop.save_plan"), \
             patch("supervisor.loop.emit_plan_status"):
            mock_replan.return_value = []
            mock_rec.return_value = []
            from supervisor.loop import _try_replan
            result = await _try_replan(plan, failed, step_logs, 0, policy)

        assert result is False

    @pytest.mark.asyncio
    async def test_try_replan_recovery_skips_full_replan_when_recovery_returns_steps(self):
        """Recoverable terminal failure uses replan_recovery when it returns subtasks."""
        plan = _make_plan()
        failed = SubTask(
            id="step_2",
            description="py_compile",
            worker="terminal",
            worker_args={"command": "python -m py_compile /tmp/x.py"},
            done_criteria="syntax ok",
            status="failed",
            error="SyntaxError: invalid syntax",
            depends_on=["step_1"],
        )
        plan.subtasks[1] = failed
        step_logs: list[dict] = []

        recovery_steps = [
            SubTask(id="rec_1", description="fix file", worker="llm", done_criteria="ok"),
        ]

        policy = MagicMock()
        policy.replan_on_failure = True
        policy.max_replans_on_failure = 2

        with patch("supervisor.loop.replan", new_callable=AsyncMock) as mock_replan, \
             patch("supervisor.loop.replan_recovery", new_callable=AsyncMock) as mock_rec, \
             patch("supervisor.loop.classify_recoverable_failure") as mock_cls, \
             patch("supervisor.loop.save_plan"), \
             patch("supervisor.loop.emit_plan_status"):
            from supervisor.failure_recovery import RecoverableInfo

            mock_cls.return_value = RecoverableInfo(
                recoverable=True,
                inferred_paths=["/tmp/x.py"],
                verify_command="python -m py_compile /tmp/x.py",
            )
            mock_rec.return_value = recovery_steps
            from supervisor.loop import _try_replan
            result = await _try_replan(plan, failed, step_logs, 0, policy)

        assert result is True
        mock_rec.assert_awaited_once()
        mock_replan.assert_not_awaited()
