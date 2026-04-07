"""
Tests for the Executor layer — every branch path through _execute_inner.

Mock points:
    - executor._build_llm_client() → fake AsyncOpenAI
    - executor.execute_tool → fake tool result

Covers:
    1. DIRECT with pre-made answer (no LLM call)
    2. DIRECT without answer (LLM generates)
    3. MEMORY with context → LLM answer
    4. MEMORY without context → failure
    5. TOOL succeeds → LLM formats
    6. TOOL fails → error message
    7. TOOL no capability → on_unresolved_tool fallback
    8. TOOL with INFORM approval → user_notice
    9. TOOL with ASK approval → awaiting_approval
   10. Blocked + agent_mode_needed → Agent Mode message
   11. Blocked (generic) → policy fallback
   12. CLARIFY → passes through
   13. reason_in_output metadata enforcement
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from schemas import (
    ApprovalLevel,
    ConstraintResult,
    DecisionMode,
    DecisionResult,
    FormulaContext,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ctx(task="test task", memory="", agent_mode=False, session_id="") -> FormulaContext:
    return FormulaContext(task=task, memory=memory, agent_mode=agent_mode, session_id=session_id)


def _decision(**kw) -> DecisionResult:
    defaults = dict(
        mode=DecisionMode.DIRECT,
        needs_external_data=False,
        intent_summary="test",
        reason="test reason",
        confidence=0.9,
    )
    defaults.update(kw)
    return DecisionResult(**defaults)


def _constraint(allowed=True, approval=ApprovalLevel.NONE,
                agent_mode_needed=False, **kw) -> ConstraintResult:
    defaults = dict(
        allowed=allowed,
        approval_required=approval,
        reason="test constraint",
        original_mode=DecisionMode.DIRECT,
        original_intent="test",
        agent_mode_needed=agent_mode_needed,
    )
    defaults.update(kw)
    return ConstraintResult(**defaults)


def _mock_llm(answer="Mock LLM answer."):
    mock = MagicMock()
    resp = MagicMock()
    resp.choices = [MagicMock()]
    resp.choices[0].message.content = answer
    mock.chat.completions.create = AsyncMock(return_value=resp)
    return mock


# ---------------------------------------------------------------------------
# 1. DIRECT with pre-made answer
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_direct_with_answer():
    from executor import execute
    result = await execute(
        _ctx(),
        _decision(direct_answer="42"),
        _constraint(),
    )
    assert result.success is True
    assert result.output == "42"
    assert result.mode_used == DecisionMode.DIRECT


# ---------------------------------------------------------------------------
# 2. DIRECT without answer → LLM generates
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_direct_llm_generates():
    from executor import execute
    mock = _mock_llm("The answer is 42.")
    with patch("executor._build_llm_client", return_value=mock):
        result = await execute(
            _ctx(task="What is the meaning of life?"),
            _decision(direct_answer=None),
            _constraint(),
        )
    assert result.success is True
    assert "42" in result.output
    assert result.mode_used == DecisionMode.DIRECT


# ---------------------------------------------------------------------------
# 3. MEMORY with context
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_memory_with_context():
    from executor import execute
    mock = _mock_llm("We discussed PostgreSQL schemas last time.")
    with patch("executor._build_llm_client", return_value=mock):
        result = await execute(
            _ctx(task="What did we talk about?", memory="Previous: PostgreSQL design"),
            _decision(mode=DecisionMode.MEMORY),
            _constraint(original_mode=DecisionMode.MEMORY),
        )
    assert result.success is True
    assert result.mode_used == DecisionMode.MEMORY
    assert "PostgreSQL" in result.output


# ---------------------------------------------------------------------------
# 4. MEMORY without context
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_memory_no_context():
    from executor import execute
    result = await execute(
        _ctx(task="What did we talk about?", memory=""),
        _decision(mode=DecisionMode.MEMORY),
        _constraint(original_mode=DecisionMode.MEMORY),
    )
    assert result.success is False
    assert result.mode_used == DecisionMode.MEMORY
    assert "memory" in result.output.lower()


# ---------------------------------------------------------------------------
# 5. TOOL succeeds
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tool_success():
    from executor import execute
    mock = _mock_llm("Python 3.13 adds free-threading support.")
    tool_result = {
        "success": True,
        "result": "Python 3.13 free-threading",
        "error": None,
        "attempts": 1,
        "elapsed": 0.3,
    }
    with patch("executor._build_llm_client", return_value=mock), \
         patch("executor.execute_tool", new=AsyncMock(return_value=tool_result)):
        result = await execute(
            _ctx(task="Search Python 3.13"),
            _decision(mode=DecisionMode.TOOL, preferred_capability="web.search"),
            _constraint(
                original_mode=DecisionMode.TOOL,
                allowed_capabilities=["web.search"],
                approval=ApprovalLevel.INFORM,
            ),
        )
    assert result.success is True
    assert result.mode_used == DecisionMode.TOOL
    assert result.capability_used == "web.search"
    assert "user_notice" in result.metadata


# ---------------------------------------------------------------------------
# 6. TOOL fails
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tool_failure():
    from executor import execute
    tool_result = {
        "success": False,
        "result": None,
        "error": "Connection timeout",
        "attempts": 3,
        "elapsed": 5.0,
    }
    with patch("executor.execute_tool", new=AsyncMock(return_value=tool_result)):
        result = await execute(
            _ctx(task="Search something"),
            _decision(mode=DecisionMode.TOOL, preferred_capability="web.search"),
            _constraint(
                original_mode=DecisionMode.TOOL,
                allowed_capabilities=["web.search"],
            ),
        )
    assert result.success is False
    assert "Connection timeout" in result.output
    assert result.capability_used == "web.search"


# ---------------------------------------------------------------------------
# 7. TOOL no capability → fallback
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tool_no_capability_fallback():
    from executor import execute
    mock = _mock_llm("I'll answer directly instead.")
    with patch("executor._build_llm_client", return_value=mock):
        result = await execute(
            _ctx(task="do something"),
            _decision(mode=DecisionMode.TOOL, preferred_capability=None),
            _constraint(original_mode=DecisionMode.TOOL, unresolved=True),
        )
    assert result.metadata.get("fallback_applied") is not None
    assert result.metadata["original_mode"] == "tool"


# ---------------------------------------------------------------------------
# 8. TOOL with ASK approval → awaiting
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tool_approval_required():
    from executor import execute
    result = await execute(
        _ctx(),
        _decision(mode=DecisionMode.TOOL, preferred_capability="filesystem.delete"),
        _constraint(
            original_mode=DecisionMode.TOOL,
            approval=ApprovalLevel.ASK,
            allowed_capabilities=["filesystem.delete"],
        ),
    )
    assert result.success is False
    assert result.metadata.get("awaiting_approval") is True
    assert "approval" in result.output.lower()


# ---------------------------------------------------------------------------
# 8b. SESSION_GRANT without grant → pending
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_session_grant_pending_without_grant():
    from executor import execute

    result = await execute(
        _ctx(session_id="sess-a"),
        _decision(
            mode=DecisionMode.TOOL,
            preferred_capability="obsidian.add_task",
            tool_args={"task": "x"},
            intent_summary="Add vault task",
        ),
        _constraint(
            original_mode=DecisionMode.TOOL,
            approval=ApprovalLevel.SESSION_GRANT,
            allowed_capabilities=["obsidian.add_task"],
        ),
    )
    assert result.success is False
    assert result.metadata.get("session_grant_pending") is True
    assert "Obsidian" in result.output


@pytest.mark.asyncio
async def test_session_grant_tool_after_grant_obsidian_session():
    from executor import execute, grant_obsidian_session

    sid = "pytest-obsidian-grant-1"
    grant_obsidian_session(sid)
    with patch("executor.execute_tool", new_callable=AsyncMock) as m_tool:
        m_tool.return_value = {
            "success": True,
            "result": '{"ok": true}',
            "attempts": 1,
            "elapsed": 0.01,
            "error": None,
        }
        with patch("executor._generate_tool_answer", new_callable=AsyncMock) as m_fmt:
            m_fmt.return_value = "Task added."
            result = await execute(
                _ctx(session_id=sid),
                _decision(
                    mode=DecisionMode.TOOL,
                    preferred_capability="obsidian.add_task",
                    tool_args={"task": "x"},
                    intent_summary="Add task",
                ),
                _constraint(
                    original_mode=DecisionMode.TOOL,
                    approval=ApprovalLevel.SESSION_GRANT,
                    allowed_capabilities=["obsidian.add_task"],
                ),
            )
    assert result.success is True
    assert result.mode_used == DecisionMode.TOOL
    assert result.capability_used == "obsidian.add_task"


# ---------------------------------------------------------------------------
# 9. Blocked + agent_mode_needed
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_blocked_agent_mode_needed():
    from executor import execute
    result = await execute(
        _ctx(),
        _decision(mode=DecisionMode.TOOL, preferred_capability="filesystem.write"),
        _constraint(allowed=False, agent_mode_needed=True,
                    original_mode=DecisionMode.TOOL),
    )
    assert result.success is False
    assert "Agent Mode" in result.output
    assert result.metadata.get("agent_mode_needed") is True
    assert result.metadata.get("blocked_capability") == "filesystem.write"


# ---------------------------------------------------------------------------
# 10. Blocked (generic) → policy fallback
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_blocked_generic_fallback():
    from executor import execute
    mock = _mock_llm("Fallback answer.")
    with patch("executor._build_llm_client", return_value=mock):
        result = await execute(
            _ctx(),
            _decision(mode=DecisionMode.TOOL, preferred_capability="some.blocked"),
            _constraint(allowed=False, agent_mode_needed=False,
                        original_mode=DecisionMode.TOOL,
                        reason="Capability blocked by policy"),
        )
    assert result.metadata.get("fallback_applied") is not None
    assert "block_reason" in result.metadata


# ---------------------------------------------------------------------------
# 11. CLARIFY mode
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_clarify_with_question():
    from executor import execute
    result = await execute(
        _ctx(),
        _decision(mode=DecisionMode.CLARIFY,
                  clarification_question="What language do you want?"),
        _constraint(original_mode=DecisionMode.CLARIFY),
    )
    assert result.success is True
    assert result.mode_used == DecisionMode.CLARIFY
    assert "language" in result.output


@pytest.mark.asyncio
async def test_clarify_no_question_uses_default():
    from executor import execute
    result = await execute(
        _ctx(),
        _decision(mode=DecisionMode.CLARIFY, clarification_question=None),
        _constraint(original_mode=DecisionMode.CLARIFY),
    )
    assert result.success is True
    assert "clarify" in result.output.lower()


# ---------------------------------------------------------------------------
# 12. reason_in_output metadata enforcement
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reason_always_injected():
    from executor import execute
    result = await execute(
        _ctx(),
        _decision(reason="User asked a factual question"),
        _constraint(),
    )
    assert "decision_reason" in result.metadata
    assert result.metadata["decision_reason"] == "User asked a factual question"
    assert "decision_mode" in result.metadata
