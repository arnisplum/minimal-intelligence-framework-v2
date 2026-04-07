"""Tests for the Verifier — pure heuristic checks, no LLM."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import asyncio
from schemas import DecisionMode, DecisionResult, ConstraintResult, ExecutionResult, ApprovalLevel
from verifier import verify


def _make_decision(**kw) -> DecisionResult:
    defaults = dict(mode=DecisionMode.DIRECT, needs_external_data=False,
                    intent_summary="test", reason="test", confidence=0.9)
    defaults.update(kw)
    return DecisionResult(**defaults)


def _make_constraint(**kw) -> ConstraintResult:
    defaults = dict(allowed=True, reason="ok", original_mode=DecisionMode.DIRECT, original_intent="test")
    defaults.update(kw)
    return ConstraintResult(**defaults)


def _make_execution(**kw) -> ExecutionResult:
    defaults = dict(success=True, output="This is a helpful answer.", mode_used=DecisionMode.DIRECT)
    defaults.update(kw)
    return ExecutionResult(**defaults)


def test_good_output_passes():
    r = asyncio.run(verify(_make_decision(), _make_constraint(), _make_execution()))
    assert r.passed is True
    assert r.quality_score >= 0.7
    assert r.recommendation == "accept"
    print("[PASS] Good output → accept")


def test_empty_output_low_score():
    r = asyncio.run(verify(
        _make_decision(), _make_constraint(),
        _make_execution(output="", success=True),
    ))
    assert r.quality_score < 0.7
    assert "empty_or_trivial_output" in r.issues
    print("[PASS] Empty output → low score")


def test_tool_mode_no_capability_issue():
    r = asyncio.run(verify(
        _make_decision(mode=DecisionMode.TOOL),
        _make_constraint(),
        _make_execution(output="Some result", mode_used=DecisionMode.TOOL, capability_used=None),
    ))
    assert "tool_mode_no_capability" in r.issues
    print("[PASS] Tool mode without capability flagged")


def test_low_confidence_issue():
    r = asyncio.run(verify(
        _make_decision(confidence=0.1),
        _make_constraint(),
        _make_execution(),
    ))
    assert "low_decision_confidence" in r.issues
    print("[PASS] Low confidence flagged")


def test_constraint_blocked_skips_verification():
    """When constraint blocks, the executor's fallback response is legitimate —
    verifier auto-accepts without penalties."""
    r = asyncio.run(verify(
        _make_decision(),
        _make_constraint(allowed=False),
        _make_execution(success=True),
    ))
    assert r.passed is True
    assert r.quality_score == 1.0
    assert r.recommendation == "accept"
    print("[PASS] Constraint blocked → verifier auto-accepts")


def test_escalate_recommendation():
    """Very low quality on an allowed request → escalate."""
    r = asyncio.run(verify(
        _make_decision(mode=DecisionMode.TOOL, confidence=0.1),
        _make_constraint(allowed=True),
        _make_execution(output="x", success=False, capability_used=None, mode_used=DecisionMode.TOOL),
    ))
    assert r.recommendation == "escalate"
    print("[PASS] Very low quality → escalate")


def test_execution_not_successful_flagged():
    r = asyncio.run(verify(
        _make_decision(),
        _make_constraint(),
        _make_execution(success=False, output="Something went wrong."),
    ))
    assert "execution_not_successful" in r.issues
    assert r.passed is False
    print("[PASS] execution.success False → issue + not passed")


def test_known_agent_failure_phrase_flagged():
    r = asyncio.run(verify(
        _make_decision(),
        _make_constraint(),
        _make_execution(
            success=True,
            output="Agent loop completed but could not produce a final answer.",
        ),
    ))
    assert "known_failure_phrase_in_output" in r.issues
    assert r.passed is False
    print("[PASS] Known failure phrase in output → flagged")


if __name__ == "__main__":
    test_good_output_passes()
    test_empty_output_low_score()
    test_tool_mode_no_capability_issue()
    test_low_confidence_issue()
    test_constraint_blocked_but_succeeded()
    test_escalate_recommendation()
    test_execution_not_successful_flagged()
    test_known_agent_failure_phrase_flagged()
    print("\n✅ All verifier tests passed!")
