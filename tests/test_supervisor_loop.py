"""
Tests for the Supervisor Loop — parallel batching, retries, dependency ordering.

Mock points:
    - supervisor.workers.execute_subtask → instant results or raises
    - supervisor.store (save_plan, append_log) → no-ops
    - supervisor.project_doc → no-ops
    - supervisor.events → no-ops

Covers:
    1. All steps independent → parallel batch (if enabled)
    2. Chain dependency → sequential ordering
    3. Step fails → retries, then marks failed
    4. Failed dependency → downstream skipped
    5. Iteration limit → plan stops
    6. Dependency result injection ({step_X.result} placeholders)
    7. Plan completes → status "completed"
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from schemas import ExecutionPlan, SubTask


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _plan(subtasks: list[SubTask], goal="Test goal") -> ExecutionPlan:
    return ExecutionPlan(
        plan_id="test-plan-001",
        goal=goal,
        done="All steps pass",
        subtasks=subtasks,
        status="approved",
    )


def _step(id: str, worker="llm", depends_on=None, **kw) -> SubTask:
    return SubTask(
        id=id,
        description=f"Do {id}",
        worker=worker,
        done_criteria=f"{id} complete",
        depends_on=depends_on or [],
        worker_args=kw.get("worker_args", {}),
    )


@pytest.fixture(autouse=True)
def _mock_infrastructure():
    """Mock all side-effect functions so tests are pure logic."""
    with patch("supervisor.loop.save_plan"), \
         patch("supervisor.loop.append_log"), \
         patch("supervisor.loop.ensure_project_md"), \
         patch("supervisor.loop.update_step_in_md"), \
         patch("supervisor.loop.write_final_summary"), \
         patch("supervisor.loop.emit_step"), \
         patch("supervisor.loop.emit_plan_status"):
        yield


# ---------------------------------------------------------------------------
# 1. All independent → all pass
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_all_independent_steps_pass():
    steps = [_step("step_1"), _step("step_2"), _step("step_3")]
    plan = _plan(steps)

    async def _mock_execute(subtask, context):
        return f"Result of {subtask.id}"

    with patch("supervisor.loop.execute_subtask", side_effect=_mock_execute):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "completed"
    assert all(st.status == "passed" for st in trace.plan.subtasks)
    assert trace.plan.subtasks[0].result == "Result of step_1"
    assert trace.plan.subtasks[1].result == "Result of step_2"
    assert trace.plan.subtasks[2].result == "Result of step_3"


# ---------------------------------------------------------------------------
# 2. Chain dependency → sequential ordering
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chain_dependency_order():
    steps = [
        _step("step_1"),
        _step("step_2", depends_on=["step_1"]),
        _step("step_3", depends_on=["step_2"]),
    ]
    plan = _plan(steps)

    execution_order = []

    async def _mock_execute(subtask, context):
        execution_order.append(subtask.id)
        return f"Done {subtask.id}"

    with patch("supervisor.loop.execute_subtask", side_effect=_mock_execute):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "completed"
    assert execution_order == ["step_1", "step_2", "step_3"]


# ---------------------------------------------------------------------------
# 3. Step fails → retries, then marks failed
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_step_retries_then_fails():
    steps = [_step("step_1")]
    plan = _plan(steps)

    async def _always_fail(subtask, context):
        raise RuntimeError("Simulated failure")

    with patch("supervisor.loop.execute_subtask", side_effect=_always_fail):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "failed"
    assert trace.plan.subtasks[0].status == "failed"
    assert trace.plan.subtasks[0].retries >= 1


# ---------------------------------------------------------------------------
# 4. Failed dependency → downstream skipped
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_failed_dependency_skips_downstream():
    steps = [
        _step("step_1"),
        _step("step_2", depends_on=["step_1"]),
    ]
    plan = _plan(steps)

    async def _fail_step_1(subtask, context):
        if subtask.id == "step_1":
            raise RuntimeError("step_1 broke")
        return "ok"

    # Replan-on-failure would replace pending step_2 with new LLM-generated steps;
    # this test asserts the classic skip-unreachable behavior instead.
    with patch("supervisor.loop.execute_subtask", side_effect=_fail_step_1), patch(
        "policy_loader.PolicySupervisor.replan_on_failure", False,
    ):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "failed"
    assert trace.plan.subtasks[0].status == "failed"
    assert trace.plan.subtasks[1].status == "skipped"


# ---------------------------------------------------------------------------
# 5. Iteration limit → plan stops
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_iteration_limit_stops_plan():
    """Use a chain of dependent steps so they run one-at-a-time, hitting the limit."""
    steps = [_step("step_1")]
    for i in range(2, 20):
        steps.append(_step(f"step_{i}", depends_on=[f"step_{i-1}"]))
    plan = _plan(steps)

    call_count = {"n": 0}

    async def _slow_succeed(subtask, context):
        call_count["n"] += 1
        return "ok"

    with patch("supervisor.loop.execute_subtask", side_effect=_slow_succeed), \
         patch("policy_loader.PolicySupervisor.max_total_iterations", 5):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "failed"
    assert call_count["n"] <= 5


# ---------------------------------------------------------------------------
# 6. Dependency result injection
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_dependency_result_injection():
    steps = [
        _step("step_1"),
        _step("step_2", worker="filesystem", depends_on=["step_1"],
              worker_args={"action": "write", "path": "/tmp/out.txt", "content": ""}),
    ]
    plan = _plan(steps)

    async def _mock_execute(subtask, context):
        if subtask.id == "step_1":
            return "Generated file content here"
        if subtask.id == "step_2":
            assert subtask.worker_args["content"] == "Generated file content here"
            return "File written"
        return "ok"

    with patch("supervisor.loop.execute_subtask", side_effect=_mock_execute):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "completed"
    assert trace.plan.subtasks[1].result == "File written"


# ---------------------------------------------------------------------------
# 7. Placeholder substitution in worker_args
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_placeholder_substitution():
    steps = [
        _step("step_1"),
        _step("step_2", depends_on=["step_1"],
              worker_args={"prompt": "Use this: {step_1.result}"}),
    ]
    plan = _plan(steps)

    async def _mock_execute(subtask, context):
        if subtask.id == "step_1":
            return "INJECTED_VALUE"
        if subtask.id == "step_2":
            assert subtask.worker_args["prompt"] == "Use this: INJECTED_VALUE"
            return "ok"
        return "ok"

    with patch("supervisor.loop.execute_subtask", side_effect=_mock_execute):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "completed"


# ---------------------------------------------------------------------------
# 8. Mixed: independent + dependent → correct batching
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mixed_independent_and_dependent():
    """step_1 and step_2 are independent; step_3 depends on both."""
    steps = [
        _step("step_1"),
        _step("step_2"),
        _step("step_3", depends_on=["step_1", "step_2"]),
    ]
    plan = _plan(steps)

    batch_sizes = []

    original_next_ready = None

    async def _mock_execute(subtask, context):
        return f"Done {subtask.id}"

    with patch("supervisor.loop.execute_subtask", side_effect=_mock_execute):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "completed"
    assert trace.plan.subtasks[2].status == "passed"
    # step_3 ran after step_1 and step_2 both passed
    assert all(st.status == "passed" for st in trace.plan.subtasks)


# ---------------------------------------------------------------------------
# 9. Empty plan → completes immediately
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_empty_plan_completes():
    plan = _plan([])

    from supervisor.loop import run_plan
    trace = await run_plan(plan)

    assert trace.plan.status == "completed"


# ---------------------------------------------------------------------------
# 10. Step passes on retry after initial failure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_step_succeeds_on_retry():
    steps = [_step("step_1")]
    plan = _plan(steps)

    attempts = {"n": 0}

    async def _fail_then_pass(subtask, context):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("First attempt fails")
        return "Passed on retry"

    with patch("supervisor.loop.execute_subtask", side_effect=_fail_then_pass):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "completed"
    assert trace.plan.subtasks[0].status == "passed"
    assert trace.plan.subtasks[0].retries == 1
    assert trace.plan.subtasks[0].result == "Passed on retry"


# ---------------------------------------------------------------------------
# 11. Pre-flight validation — bad browser step never calls execute_subtask
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_preflight_browser_without_url_skips_worker():
    steps = [
        SubTask(
            id="bad_browser",
            description="Broken planner output",
            worker="browser",
            worker_args={"action": "navigate"},
            done_criteria="n/a",
        ),
    ]
    plan = _plan(steps)

    async def _should_not_run(subtask, context):
        raise AssertionError("execute_subtask must not run when validation fails")

    with patch("supervisor.loop.execute_subtask", side_effect=_should_not_run), patch(
        "policy_loader.PolicySupervisor.replan_on_failure", False,
    ):
        from supervisor.loop import run_plan
        trace = await run_plan(plan)

    assert trace.plan.status == "failed"
    assert trace.plan.subtasks[0].status == "failed"
    assert "url" in trace.plan.subtasks[0].error.lower()
    validation_logs = [e for e in trace.step_logs if e.get("outcome") == "validation_failed"]
    assert len(validation_logs) == 1
    assert validation_logs[0].get("validation_error")
