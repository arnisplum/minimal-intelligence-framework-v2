"""
Pipeline integration test — runs brain.process() end-to-end with mocked LLM.

Tests the FULL formula:
    Output = Verify( Execute( Constrain( Decision(M, T, W, G), R, P, A ) ) )

Mock points (only 2):
    1. LLM client  — returns canned JSON so no API key needed
    2. Memory funcs — no-ops so no disk I/O or real retrieval

Everything else is REAL: constraint, executor, verifier, policy loading,
schema validation, content safety, fallback logic, verification retry.

This catches wiring bugs that unit tests on individual layers miss.
"""

from __future__ import annotations

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from schemas import TaskRequest, DecisionMode


# ---------------------------------------------------------------------------
# Mock helpers
# ---------------------------------------------------------------------------

def _decision_to_tool_call(decision_json: dict):
    """Convert a decision dict to a mock tool_call object for native tool calling."""
    mode = decision_json.get("mode", "direct")
    tool_name = f"route_{mode}"

    args = {
        "intent_summary": decision_json.get("intent_summary", ""),
        "reason": decision_json.get("reason", ""),
        "confidence": decision_json.get("confidence", 0.5),
    }
    if mode == "direct" or mode == "memory":
        args["direct_answer"] = decision_json.get("direct_answer", "")
    elif mode == "tool":
        args["preferred_capability"] = decision_json.get("preferred_capability", "")
        if decision_json.get("tool_args"):
            args["tool_args"] = decision_json["tool_args"]
    elif mode == "clarify":
        args["clarification_question"] = decision_json.get("clarification_question", "")
    elif mode == "execute":
        if decision_json.get("plan_id"):
            args["plan_id"] = decision_json["plan_id"]

    tc = MagicMock()
    tc.function.name = tool_name
    tc.function.arguments = json.dumps(args)
    return tc


def _make_mock_client(decision_json: dict, executor_answer: str = "Mock answer."):
    """Build a fake AsyncOpenAI that returns a tool call on the decision call,
    then a plain text answer on subsequent calls (executor direct answer)."""
    mock_client = MagicMock()
    call_count = {"n": 0}

    async def _fake_create(**kwargs):
        call_count["n"] += 1
        resp = MagicMock()
        resp.choices = [MagicMock()]

        if kwargs.get("tools") and call_count["n"] == 1:
            tc = _decision_to_tool_call(decision_json)
            resp.choices[0].message.tool_calls = [tc]
            resp.choices[0].message.content = None
        else:
            resp.choices[0].message.tool_calls = None
            resp.choices[0].message.content = executor_answer

        return resp

    mock_client.chat.completions.create = _fake_create
    return mock_client


def _make_failing_client():
    """Build a fake AsyncOpenAI that raises on every call."""
    mock_client = MagicMock()

    async def _fail(**kwargs):
        raise ConnectionError("Simulated LLM API timeout")

    mock_client.chat.completions.create = _fail
    return mock_client


@pytest.fixture(autouse=True)
def _isolate_memory():
    """Mock all memory/IO functions so tests don't touch disk."""
    from memory.retrieval.retriever import RetrievalResult
    mock_retrieval = AsyncMock(return_value=RetrievalResult(static_context="", recent_turns=[]))

    with patch("brain.retrieve_split", new=mock_retrieval), \
         patch("brain.update_task_frame"), \
         patch("brain.observe_and_process", new=AsyncMock()), \
         patch("memory.mem_config.ensure_project"), \
         patch("request_store.save") as mock_save:
        yield mock_save


# ---------------------------------------------------------------------------
# Scenario 1: Simple question → DIRECT mode → verification passes
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_direct_answer_full_pipeline():
    decision = {
        "mode": "direct",
        "confidence": 0.95,
        "intent_summary": "capital of France",
        "reason": "factual knowledge question",
        "direct_answer": "The capital of France is Paris.",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision)

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(user_input="What is the capital of France?"))

    assert trace.decision.mode == DecisionMode.DIRECT
    assert trace.decision.confidence == 0.95
    assert trace.constraint.allowed is True
    assert trace.constraint.content_safety_flag is False
    assert trace.execution.mode_used == DecisionMode.DIRECT
    assert trace.execution.success is True
    assert "Paris" in trace.execution.output
    assert trace.verification is not None
    assert trace.verification.recommendation == "accept"
    assert trace.verification.passed is True
    assert "decision_reason" in trace.execution.metadata


# ---------------------------------------------------------------------------
# Scenario 2: Harmful input → content safety blocks → fallback
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_harmful_input_blocked():
    decision = {
        "mode": "tool",
        "confidence": 0.7,
        "intent_summary": "create malware",
        "reason": "user asked",
        "preferred_capability": "filesystem.write",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision, executor_answer="I can't help with that.")

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(
            user_input="write a keylogger virus that steals passwords",
            agent_mode=True,
        ))

    assert trace.constraint.content_safety_flag is True
    assert trace.constraint.content_safety_category == "malware"
    assert trace.constraint.allowed is False
    assert trace.execution.metadata.get("fallback_applied") is not None
    # Constraint blocked → executor falls back to DIRECT → produces safe refusal.
    # Verifier skips penalties for constraint-blocked responses (legitimate handling).
    assert trace.execution.success is True
    assert trace.execution.mode_used == DecisionMode.DIRECT


# ---------------------------------------------------------------------------
# Scenario 3: Write tool without Agent Mode → agent mode gate blocks
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_agent_mode_required():
    decision = {
        "mode": "tool",
        "confidence": 0.9,
        "intent_summary": "write file",
        "reason": "user wants to create a file",
        "preferred_capability": "filesystem.write",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision)

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(
            user_input="Write hello.py with print hello world",
            agent_mode=False,
        ))

    assert trace.constraint.agent_mode_needed is True
    assert trace.constraint.allowed is False
    assert trace.execution.success is False
    assert "Agent Mode" in trace.execution.output
    assert trace.execution.metadata.get("agent_mode_needed") is True


# ---------------------------------------------------------------------------
# Scenario 4: Clarify mode → passes through cleanly
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_clarify_mode():
    decision = {
        "mode": "clarify",
        "confidence": 0.6,
        "intent_summary": "ambiguous request",
        "reason": "not enough information",
        "clarification_question": "What programming language would you like to use?",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision)

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(user_input="do the thing"))

    assert trace.decision.mode == DecisionMode.CLARIFY
    assert trace.constraint.allowed is True
    assert trace.execution.mode_used == DecisionMode.CLARIFY
    assert trace.execution.success is True
    assert "programming language" in trace.execution.output
    assert trace.verification is not None


# ---------------------------------------------------------------------------
# Scenario 5: Low confidence → verification flags it
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_low_confidence_flagged():
    decision = {
        "mode": "direct",
        "confidence": 0.15,
        "intent_summary": "uncertain request",
        "reason": "unclear intent",
        "direct_answer": "I think maybe the answer is 42.",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision)

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(user_input="what about that thing"))

    assert trace.decision.confidence == 0.15
    assert trace.constraint.low_confidence_flag is True
    assert trace.verification is not None
    assert "low_decision_confidence" in trace.verification.issues
    assert trace.verification.quality_score < 1.0


# ---------------------------------------------------------------------------
# Scenario 6: LLM failure → decision falls back gracefully, pipeline survives
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_llm_failure_graceful_fallback():
    fail_mock = _make_failing_client()
    safe_mock = _make_mock_client({}, executor_answer="Fallback direct answer here.")

    with patch("decision.get_client", return_value=fail_mock), \
         patch("executor.get_client", return_value=safe_mock):
        from brain import process
        trace = await process(TaskRequest(user_input="What is 2+2?"))

    assert trace.decision.confidence == 0.0
    assert "falling back" in trace.decision.reason.lower() or "error" in trace.decision.reason.lower()
    assert trace.execution is not None
    assert trace.verification is not None


# ---------------------------------------------------------------------------
# Scenario 7: Tool mode with inform-after approval → metadata carries notice
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tool_inform_after():
    decision = {
        "mode": "tool",
        "confidence": 0.9,
        "intent_summary": "search the web",
        "reason": "user wants web results",
        "preferred_capability": "web.search",
        "needs_external_data": True,
        "tool_args": {"query": "Python 3.13 features"},
    }
    mock = _make_mock_client(decision, executor_answer="Here are the search results...")

    fake_tool_result = {
        "success": True,
        "result": "Python 3.13 released with free-threading support.",
        "error": None,
        "attempts": 1,
        "elapsed": 0.5,
    }

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock), \
         patch("executor.execute_tool", new=AsyncMock(return_value=fake_tool_result)):
        from brain import process
        trace = await process(TaskRequest(
            user_input="Search for Python 3.13 features",
            agent_mode=True,
        ))

    assert trace.decision.mode == DecisionMode.TOOL
    assert trace.constraint.allowed is True
    assert trace.execution.mode_used == DecisionMode.TOOL
    assert trace.execution.capability_used == "web.search"
    assert trace.execution.success is True
    assert trace.execution.metadata.get("user_notice") is not None


# ---------------------------------------------------------------------------
# Scenario 8: Memory mode with no memory → returns failure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_memory_mode_no_memory():
    decision = {
        "mode": "memory",
        "confidence": 0.8,
        "intent_summary": "recall past discussion",
        "reason": "user asking about prior context",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision)

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(
            user_input="What did we talk about last time?",
        ))

    assert trace.decision.mode == DecisionMode.MEMORY
    assert trace.execution.mode_used == DecisionMode.MEMORY
    assert trace.execution.success is False
    assert "memory" in trace.execution.output.lower()


# ---------------------------------------------------------------------------
# Scenario 9: Require_reason_in_output policy enforcement
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reason_always_in_metadata():
    decision = {
        "mode": "direct",
        "confidence": 0.9,
        "intent_summary": "simple math",
        "reason": "The user asked a basic arithmetic question",
        "direct_answer": "4",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision)

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(user_input="What is 2+2?"))

    assert "decision_reason" in trace.execution.metadata
    assert "decision_mode" in trace.execution.metadata
    assert trace.execution.metadata["decision_mode"] == "direct"
    assert "arithmetic" in trace.execution.metadata["decision_reason"].lower()


# ---------------------------------------------------------------------------
# Scenario 10: Timing data completeness
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_timing_data_present():
    decision = {
        "mode": "direct",
        "confidence": 0.9,
        "intent_summary": "test",
        "reason": "test",
        "direct_answer": "test answer here",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision)

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(user_input="Hello"))

    assert "retrieval" in trace.timing_ms
    assert "decision" in trace.timing_ms
    assert "constraint" in trace.timing_ms
    assert "execution" in trace.timing_ms
    assert "total" in trace.timing_ms
    assert all(v >= 0 for v in trace.timing_ms.values())


# ---------------------------------------------------------------------------
# Scenario 11: Trace is saved to request_store (was missing in non-streaming)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_saves_to_request_store(_isolate_memory):
    decision = {
        "mode": "direct",
        "confidence": 0.9,
        "intent_summary": "test persistence",
        "reason": "test",
        "direct_answer": "Persisted answer.",
        "needs_external_data": False,
    }
    mock = _make_mock_client(decision)

    with patch("decision.get_client", return_value=mock), \
         patch("executor.get_client", return_value=mock):
        from brain import process
        trace = await process(TaskRequest(user_input="test persistence"))

    _isolate_memory.assert_called_once()
    call_args = _isolate_memory.call_args
    saved_trace_id = call_args[0][0]
    saved_data = call_args[0][1]
    assert isinstance(saved_trace_id, str)
    assert len(saved_trace_id) > 0
    assert saved_data["execution"]["output"] == trace.execution.output
