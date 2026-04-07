"""
Agent Loop unit tests — verifies the ReAct loop with mocked LLM and tools.

Tests:
    1. Loop exits when LLM produces a final answer (no tool calls)
    2. Loop executes a tool call and then gets a final answer
    3. max_iterations guard stops the loop
    4. max_tool_calls guard stops the loop
    5. Blocked tool produces a blocked message and the loop continues
    6. Cancellation via channel stops the loop
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from schemas import (
    ConstraintResult,
    DecisionMode,
    DecisionResult,
    FormulaContext,
    ApprovalLevel,
)


def _make_ctx(task: str = "test task") -> FormulaContext:
    return FormulaContext(
        task=task,
        memory="",
        recent_turns=[],
        agent_mode=True,
    )


def _make_decision() -> DecisionResult:
    return DecisionResult(
        mode=DecisionMode.AGENT,
        needs_external_data=True,
        intent_summary="Test agent task",
        reason="Needs multi-tool research",
        preferred_capability=None,
        confidence=0.9,
    )


def _make_constraint(allowed: bool = True) -> ConstraintResult:
    return ConstraintResult(
        allowed=allowed,
        allowed_capabilities=["web.search", "filesystem.read"] if allowed else [],
        approval_required=ApprovalLevel.NONE,
        reason="Agent loop permitted" if allowed else "Blocked",
        original_mode=DecisionMode.AGENT,
        original_intent="Test agent task",
    )


def _mock_message(content: str | None = None, tool_calls: list | None = None):
    """Create a mock ChatCompletion message."""
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = tool_calls or []
    if not tool_calls:
        msg.tool_calls = None
    msg.model_dump = MagicMock(return_value={
        "role": "assistant",
        "content": content,
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments},
            }
            for tc in (tool_calls or [])
        ] or None,
    })
    return msg


def _mock_tool_call(call_id: str, name: str, arguments: dict):
    tc = MagicMock()
    tc.id = call_id
    tc.function = MagicMock()
    tc.function.name = name
    tc.function.arguments = json.dumps(arguments)
    return tc


def _mock_completion(message):
    resp = MagicMock()
    choice = MagicMock()
    choice.message = message
    resp.choices = [choice]
    return resp


# ---------------------------------------------------------------------------
# Test 1: Final answer on first call (no tool calls)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_final_answer_no_tools():
    """LLM responds with content and no tool_calls → loop exits immediately."""
    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(
        return_value=_mock_completion(_mock_message(content="The answer is 42."))
    )

    with (
        patch("agent_loop.get_client", return_value=mock_client),
        patch("agent_loop.openai_tool_schemas", return_value=[
            {"type": "function", "function": {"name": "web.search", "description": "Search", "parameters": {}}}
        ]),
    ):
        from agent_loop import run

        result = await run(_make_ctx(), _make_decision(), _make_constraint())

    assert result.success is True
    assert result.output == "The answer is 42."
    assert result.mode_used == DecisionMode.AGENT
    assert result.metadata["iterations"] == 1
    assert result.metadata["total_tool_calls"] == 0


# ---------------------------------------------------------------------------
# Test 2: One tool call then final answer
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tool_call_then_answer():
    """LLM calls a tool, gets result, then produces final answer."""
    tc = _mock_tool_call("call_1", "web.search", {"query": "test"})
    tool_msg = _mock_message(tool_calls=[tc])
    final_msg = _mock_message(content="Based on search results: found it.")

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(side_effect=[
        _mock_completion(tool_msg),
        _mock_completion(final_msg),
    ])

    mock_tool_result = {"success": True, "result": "Search result data", "error": None}

    with (
        patch("agent_loop.get_client", return_value=mock_client),
        patch("agent_loop.openai_tool_schemas", return_value=[
            {"type": "function", "function": {"name": "web.search", "description": "Search", "parameters": {}}}
        ]),
        patch("agent_loop.execute_tool", AsyncMock(return_value=mock_tool_result)),
        patch("agent_loop.constrain", return_value=_make_constraint()),
    ):
        from agent_loop import run

        result = await run(_make_ctx(), _make_decision(), _make_constraint())

    assert result.success is True
    assert "found it" in result.output
    assert result.metadata["total_tool_calls"] == 1
    assert result.metadata["iterations"] == 2


# ---------------------------------------------------------------------------
# Test 3: max_iterations guard
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_max_iterations_guard():
    """Loop stops after max_iterations even if LLM keeps calling tools."""
    tc = _mock_tool_call("call_x", "web.search", {"query": "loop"})
    tool_msg = _mock_message(tool_calls=[tc])
    synth_msg = _mock_message(content="Partial answer after guard.")

    mock_client = AsyncMock()
    # Return tool calls for many iterations, then final synthesis
    mock_client.chat.completions.create = AsyncMock(side_effect=[
        _mock_completion(tool_msg),
        _mock_completion(tool_msg),
        _mock_completion(tool_msg),
        # After 3 iterations (our test max), synthesis call:
        _mock_completion(synth_msg),
    ])

    mock_tool_result = {"success": True, "result": "data", "error": None}

    with (
        patch("agent_loop.get_client", return_value=mock_client),
        patch("agent_loop.openai_tool_schemas", return_value=[
            {"type": "function", "function": {"name": "web.search", "description": "Search", "parameters": {}}}
        ]),
        patch("agent_loop.execute_tool", AsyncMock(return_value=mock_tool_result)),
        patch("agent_loop.constrain", return_value=_make_constraint()),
        patch("agent_loop.PolicyAgentLoop.max_iterations", 3),
        patch("agent_loop.PolicyAgentLoop.max_tool_calls", 100),
        patch("agent_loop.PolicyAgentLoop.timeout_seconds", 300),
    ):
        from agent_loop import run

        result = await run(_make_ctx(), _make_decision(), _make_constraint())

    assert result.success is True
    assert result.metadata["guard_triggered"] is True
    assert result.metadata["iterations"] == 3


# ---------------------------------------------------------------------------
# Test 4: max_tool_calls guard
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_max_tool_calls_guard():
    """Loop stops after max_tool_calls is reached."""
    tc1 = _mock_tool_call("c1", "web.search", {"query": "a"})
    tc2 = _mock_tool_call("c2", "web.search", {"query": "b"})
    # Two tool calls in one message, limit is 2 total
    tool_msg = _mock_message(tool_calls=[tc1, tc2])
    synth_msg = _mock_message(content="Done after tool limit.")

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(side_effect=[
        _mock_completion(tool_msg),
        _mock_completion(synth_msg),
    ])

    mock_tool_result = {"success": True, "result": "data", "error": None}

    with (
        patch("agent_loop.get_client", return_value=mock_client),
        patch("agent_loop.openai_tool_schemas", return_value=[
            {"type": "function", "function": {"name": "web.search", "description": "Search", "parameters": {}}}
        ]),
        patch("agent_loop.execute_tool", AsyncMock(return_value=mock_tool_result)),
        patch("agent_loop.constrain", return_value=_make_constraint()),
        patch("agent_loop.PolicyAgentLoop.max_iterations", 100),
        patch("agent_loop.PolicyAgentLoop.max_tool_calls", 2),
        patch("agent_loop.PolicyAgentLoop.timeout_seconds", 300),
    ):
        from agent_loop import run

        result = await run(_make_ctx(), _make_decision(), _make_constraint())

    assert result.metadata["total_tool_calls"] == 2
    assert result.metadata["guard_triggered"] is True


# ---------------------------------------------------------------------------
# Test 5: Blocked tool continues loop
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_blocked_tool_continues():
    """When a tool is blocked, the loop appends a blocked message and continues."""
    tc = _mock_tool_call("call_b", "filesystem.write", {"path": "/etc/passwd", "content": "bad"})
    tool_msg = _mock_message(tool_calls=[tc])
    final_msg = _mock_message(content="I couldn't write that file.")

    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(side_effect=[
        _mock_completion(tool_msg),
        _mock_completion(final_msg),
    ])

    blocked_constraint = ConstraintResult(
        allowed=False,
        allowed_capabilities=[],
        approval_required=ApprovalLevel.NONE,
        reason="Capability blocked by policy",
        original_mode=DecisionMode.TOOL,
        original_intent="Agent loop tool call: filesystem.write",
    )

    with (
        patch("agent_loop.get_client", return_value=mock_client),
        patch("agent_loop.openai_tool_schemas", return_value=[
            {"type": "function", "function": {"name": "filesystem.write", "description": "Write", "parameters": {}}}
        ]),
        patch("agent_loop.constrain", return_value=blocked_constraint),
    ):
        from agent_loop import run

        result = await run(_make_ctx(), _make_decision(), _make_constraint())

    assert result.success is True
    assert result.metadata["total_tool_calls"] == 0


# ---------------------------------------------------------------------------
# Test 6: Cancellation via channel
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_cancellation_via_channel():
    """Setting channel.is_cancelled stops the loop."""
    mock_channel = MagicMock()
    mock_channel.is_cancelled = True
    mock_channel.emit = AsyncMock()

    synth_msg = _mock_message(content="Cancelled early.")
    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=_mock_completion(synth_msg))

    with (
        patch("agent_loop.get_client", return_value=mock_client),
        patch("agent_loop.openai_tool_schemas", return_value=[
            {"type": "function", "function": {"name": "web.search", "description": "Search", "parameters": {}}}
        ]),
    ):
        from agent_loop import run

        result = await run(
            _make_ctx(), _make_decision(), _make_constraint(),
            channel=mock_channel,
        )

    assert result.metadata["guard_triggered"] is True
    assert result.metadata["iterations"] == 1
    assert result.metadata["total_tool_calls"] == 0
