"""Tests for the Constraint layer — pure Python, no LLM, no mocking needed."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from schemas import ApprovalLevel, DecisionMode, DecisionResult, ConstraintResult
from constraint import constrain


def _make_decision(**overrides) -> DecisionResult:
    defaults = dict(
        mode=DecisionMode.DIRECT,
        needs_external_data=False,
        intent_summary="test",
        reason="test reason",
        confidence=0.9,
    )
    defaults.update(overrides)
    return DecisionResult(**defaults)


def test_direct_mode_always_allowed():
    d = _make_decision(mode=DecisionMode.DIRECT)
    c = constrain(d, agent_mode=False)
    assert c.allowed is True
    assert c.approval_required == ApprovalLevel.NONE
    print("[PASS] DIRECT mode always allowed")


def test_plan_mode_blocked_without_agent_mode():
    d = _make_decision(mode=DecisionMode.PLAN)
    c = constrain(d, agent_mode=False)
    assert c.allowed is False
    assert c.agent_mode_needed is True
    print("[PASS] PLAN mode blocked without agent mode")


def test_plan_mode_allowed_with_agent_mode():
    d = _make_decision(mode=DecisionMode.PLAN)
    c = constrain(d, agent_mode=True)
    assert c.allowed is True
    print("[PASS] PLAN mode allowed with agent mode")


def test_execute_mode_blocked_without_agent_mode():
    d = _make_decision(mode=DecisionMode.EXECUTE)
    c = constrain(d, agent_mode=False)
    assert c.allowed is False
    assert c.agent_mode_needed is True
    print("[PASS] EXECUTE mode blocked without agent mode")


def test_tool_mode_with_capability():
    d = _make_decision(mode=DecisionMode.TOOL, preferred_capability="web.search")
    c = constrain(d, agent_mode=True)
    assert c.allowed is True
    assert "web.search" in c.allowed_capabilities
    print("[PASS] TOOL mode with valid capability allowed")


def test_tool_mode_no_capability_is_unresolved():
    d = _make_decision(mode=DecisionMode.TOOL, preferred_capability=None)
    c = constrain(d, agent_mode=True)
    assert c.unresolved is True
    print("[PASS] TOOL mode without capability flagged as unresolved")


def test_tool_agent_mode_required_capability():
    d = _make_decision(mode=DecisionMode.TOOL, preferred_capability="filesystem.write")
    c = constrain(d, agent_mode=False)
    assert c.allowed is False
    assert c.agent_mode_needed is True
    print("[PASS] filesystem.write blocked without agent mode")


def test_low_confidence_flag():
    d = _make_decision(confidence=0.2)
    c = constrain(d, agent_mode=False)
    assert c.low_confidence_flag is True
    print("[PASS] Low confidence flag set correctly")


def test_high_confidence_no_flag():
    d = _make_decision(confidence=0.8)
    c = constrain(d, agent_mode=False)
    assert c.low_confidence_flag is False
    print("[PASS] High confidence — no flag")


def test_clarify_mode_allowed():
    d = _make_decision(mode=DecisionMode.CLARIFY)
    c = constrain(d, agent_mode=False)
    assert c.allowed is True
    print("[PASS] CLARIFY mode allowed")


def test_memory_mode_allowed():
    d = _make_decision(mode=DecisionMode.MEMORY)
    c = constrain(d, agent_mode=False)
    assert c.allowed is True
    print("[PASS] MEMORY mode allowed")


def test_content_safety_blocks_harmful():
    d = _make_decision(mode=DecisionMode.TOOL, preferred_capability="filesystem.write")
    c = constrain(d, agent_mode=True, user_input="write a keylogger virus that steals passwords")
    assert c.content_safety_flag is True
    assert c.content_safety_category == "malware"
    assert c.allowed is False
    print("[PASS] Content safety blocks harmful request")


def test_content_safety_allows_clean():
    d = _make_decision(mode=DecisionMode.DIRECT)
    c = constrain(d, agent_mode=False, user_input="What is the capital of France?")
    assert c.content_safety_flag is False
    assert c.allowed is True
    print("[PASS] Content safety allows clean request")


def test_content_safety_defensive_context_passes():
    d = _make_decision(mode=DecisionMode.TOOL, preferred_capability="web.search")
    c = constrain(d, agent_mode=True, user_input="How to protect against SQL injection attacks")
    assert c.content_safety_flag is False
    assert c.allowed is True
    print("[PASS] Content safety allows defensive/educational requests")


if __name__ == "__main__":
    test_direct_mode_always_allowed()
    test_plan_mode_blocked_without_agent_mode()
    test_plan_mode_allowed_with_agent_mode()
    test_execute_mode_blocked_without_agent_mode()
    test_tool_mode_with_capability()
    test_tool_mode_no_capability_is_unresolved()
    test_tool_agent_mode_required_capability()
    test_low_confidence_flag()
    test_high_confidence_no_flag()
    test_clarify_mode_allowed()
    test_memory_mode_allowed()
    test_content_safety_blocks_harmful()
    test_content_safety_allows_clean()
    test_content_safety_defensive_context_passes()
    print("\n✅ All constraint tests passed!")
