"""
Tests for the Decision layer — pure functions + LLM failure fallback.

Covers:
    - Content fallback parsing (clean JSON, markdown-wrapped, trailing text, no JSON)
    - Tool call result parsing (route_direct, route_tool, etc.)
    - Mode coercion (valid modes, unknown → policy fallback)
    - User message building (all fields, minimal, agent mode variants)
"""

from __future__ import annotations

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from schemas import DecisionMode, FormulaContext


# ---------------------------------------------------------------------------
# _parse_content_fallback  (replaces old _parse_llm_json tests)
# ---------------------------------------------------------------------------

def test_parse_clean_json():
    from decision import _parse_content_fallback
    result = _parse_content_fallback('{"mode": "direct", "confidence": 0.9}', "test")
    assert result.mode == DecisionMode.DIRECT
    assert result.confidence == 0.9


def test_parse_markdown_wrapped_json():
    from decision import _parse_content_fallback
    raw = '```json\n{"mode": "tool", "confidence": 0.8}\n```'
    result = _parse_content_fallback(raw, "test")
    assert result.mode == DecisionMode.TOOL


def test_parse_markdown_no_language_tag():
    from decision import _parse_content_fallback
    raw = '```\n{"mode": "clarify"}\n```'
    result = _parse_content_fallback(raw, "test")
    assert result.mode == DecisionMode.CLARIFY


def test_parse_trailing_text():
    from decision import _parse_content_fallback
    raw = '{"mode": "direct", "confidence": 0.5}\n\nHere is some extra explanation.'
    result = _parse_content_fallback(raw, "test")
    assert result.mode == DecisionMode.DIRECT


def test_parse_leading_text_then_json():
    from decision import _parse_content_fallback
    raw = 'Sure, here is the result: {"mode": "memory"}'
    result = _parse_content_fallback(raw, "test")
    assert result.mode == DecisionMode.MEMORY


def test_parse_no_json_returns_fallback():
    from decision import _parse_content_fallback
    from policy_loader import PolicyFallbacks
    result = _parse_content_fallback("This is just plain text with no JSON at all", "test")
    assert result.mode == PolicyFallbacks.on_decision_error
    assert result.confidence == 0.0


def test_parse_empty_string_returns_fallback():
    from decision import _parse_content_fallback
    from policy_loader import PolicyFallbacks
    result = _parse_content_fallback("", "test")
    assert result.mode == PolicyFallbacks.on_decision_error


# ---------------------------------------------------------------------------
# _parse_tool_call_result
# ---------------------------------------------------------------------------

def test_parse_tool_call_none_for_no_calls():
    from decision import _parse_tool_call_result

    class FakeMessage:
        tool_calls = None
        content = "Hello"

    assert _parse_tool_call_result(FakeMessage()) is None


def test_parse_tool_call_route_direct():
    from decision import _parse_tool_call_result

    class FakeFunction:
        name = "route_direct"
        arguments = json.dumps({
            "intent_summary": "Add numbers",
            "reason": "Simple arithmetic",
            "confidence": 0.95,
            "direct_answer": "7",
        })

    class FakeToolCall:
        function = FakeFunction()

    class FakeMessage:
        tool_calls = [FakeToolCall()]

    result = _parse_tool_call_result(FakeMessage())
    assert result is not None
    assert result.mode == DecisionMode.DIRECT
    assert result.confidence == 0.95
    assert result.direct_answer == "7"
    assert result.needs_external_data is False


def test_parse_tool_call_route_tool():
    from decision import _parse_tool_call_result

    class FakeFunction:
        name = "route_tool"
        arguments = json.dumps({
            "intent_summary": "Read a file",
            "reason": "User wants to see code",
            "confidence": 0.9,
            "preferred_capability": "code.read",
            "tool_args": {"path": "brain.py"},
        })

    class FakeToolCall:
        function = FakeFunction()

    class FakeMessage:
        tool_calls = [FakeToolCall()]

    result = _parse_tool_call_result(FakeMessage())
    assert result is not None
    assert result.mode == DecisionMode.TOOL
    assert result.preferred_capability == "code.read"
    assert result.tool_args == {"path": "brain.py"}
    assert result.needs_external_data is True


def test_parse_tool_call_unknown_tool():
    from decision import _parse_tool_call_result

    class FakeFunction:
        name = "route_unknown"
        arguments = "{}"

    class FakeToolCall:
        function = FakeFunction()

    class FakeMessage:
        tool_calls = [FakeToolCall()]

    result = _parse_tool_call_result(FakeMessage())
    assert result is None


# ---------------------------------------------------------------------------
# _coerce_mode
# ---------------------------------------------------------------------------

def test_coerce_valid_modes():
    from decision import _coerce_mode
    assert _coerce_mode("direct") == DecisionMode.DIRECT
    assert _coerce_mode("tool") == DecisionMode.TOOL
    assert _coerce_mode("memory") == DecisionMode.MEMORY
    assert _coerce_mode("clarify") == DecisionMode.CLARIFY
    assert _coerce_mode("plan") == DecisionMode.PLAN
    assert _coerce_mode("execute") == DecisionMode.EXECUTE


def test_coerce_unknown_mode_falls_back():
    from decision import _coerce_mode
    from policy_loader import PolicyFallbacks
    result = _coerce_mode("banana")
    assert result == PolicyFallbacks.on_unknown_mode_value


def test_coerce_empty_string_falls_back():
    from decision import _coerce_mode
    from policy_loader import PolicyFallbacks
    result = _coerce_mode("")
    assert result == PolicyFallbacks.on_unknown_mode_value


# ---------------------------------------------------------------------------
# _build_user_message
# ---------------------------------------------------------------------------

def test_build_message_all_fields():
    from decision import _build_user_message
    ctx = FormulaContext(
        memory="Previous conversation about databases",
        task="Create a user table",
        why="Need persistent storage",
        goal="Working PostgreSQL schema",
        agent_mode=True,
    )
    msg = _build_user_message(ctx)
    assert "M (memory):" in msg
    assert "T (task): Create a user table" in msg
    assert "W (why): Need persistent storage" in msg
    assert "G (goal): Working PostgreSQL schema" in msg
    assert "ENABLED" in msg


def test_build_message_minimal():
    from decision import _build_user_message
    ctx = FormulaContext(task="Hello", agent_mode=False)
    msg = _build_user_message(ctx)
    assert "T (task): Hello" in msg
    assert "M (memory)" not in msg
    assert "W (why)" not in msg
    assert "G (goal)" not in msg
    assert "DISABLED" in msg


def test_build_message_memory_comes_first():
    from decision import _build_user_message
    ctx = FormulaContext(memory="some context", task="do thing", agent_mode=False)
    msg = _build_user_message(ctx)
    lines = msg.strip().splitlines()
    assert lines[0].startswith("M (memory):")
    assert lines[1].startswith("T (task):")
