"""Tests for policy_loader — validates policy.json loads correctly."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from schemas import DecisionMode


def test_policy_rules():
    from policy_loader import PolicyRules
    assert isinstance(PolicyRules.max_tool_retries, int)
    assert PolicyRules.max_tool_retries > 0
    assert isinstance(PolicyRules.no_fabricated_tool_results, bool)
    assert isinstance(PolicyRules.max_plan_steps, int)
    print("[PASS] PolicyRules loads correctly")


def test_policy_permissions():
    from policy_loader import PolicyPermissions
    assert isinstance(PolicyPermissions.approval_required, frozenset)
    assert isinstance(PolicyPermissions.agent_mode_required, frozenset)
    assert "filesystem.write" in PolicyPermissions.agent_mode_required
    print("[PASS] PolicyPermissions loads correctly")


def test_policy_capabilities():
    from policy_loader import PolicyCapabilities
    entries = PolicyCapabilities.all_entries()
    assert isinstance(entries, dict)
    assert "web.search" in entries or "filesystem.read" in entries
    print("[PASS] PolicyCapabilities loads correctly")


def test_policy_retrieval():
    from policy_loader import PolicyRetrieval
    assert isinstance(PolicyRetrieval.always_include_runtime_line, bool)
    assert PolicyRetrieval.runtime_detail_max_chars > 0
    assert isinstance(PolicyRetrieval.system_context_triggers, frozenset)
    assert "obsidian" in PolicyRetrieval.system_context_triggers
    print("[PASS] PolicyRetrieval loads correctly")


def test_policy_fallbacks():
    from policy_loader import PolicyFallbacks
    assert isinstance(PolicyFallbacks.on_blocked_mode, DecisionMode)
    assert isinstance(PolicyFallbacks.on_decision_error, DecisionMode)
    assert isinstance(PolicyFallbacks.on_unresolved_tool, DecisionMode)
    print("[PASS] PolicyFallbacks loads correctly")


def test_policy_verification():
    from policy_loader import PolicyVerification
    assert isinstance(PolicyVerification.enabled, bool)
    assert 0 <= PolicyVerification.min_quality_score <= 1
    assert PolicyVerification.max_retries >= 0
    assert PolicyVerification.escalation_action in ("clarify", "fail", "retry")
    print("[PASS] PolicyVerification loads correctly")


def test_policy_supervisor():
    from policy_loader import PolicySupervisor
    assert isinstance(PolicySupervisor.enabled, bool)
    assert PolicySupervisor.max_subtasks > 0
    assert PolicySupervisor.max_retries_per_subtask >= 0
    assert PolicySupervisor.terminal_timeout > 0
    assert isinstance(PolicySupervisor.require_approval, bool)
    assert isinstance(PolicySupervisor.parallel_subtasks, bool)
    print("[PASS] PolicySupervisor loads correctly")


def test_policy_content_safety():
    from policy_loader import PolicyContentSafety
    assert isinstance(PolicyContentSafety.enabled, bool)
    assert PolicyContentSafety.action in ("block", "warn")
    print("[PASS] PolicyContentSafety loads correctly")


def test_policy_llm():
    from policy_loader import PolicyLLM
    assert isinstance(PolicyLLM.decision_model, str)
    assert len(PolicyLLM.decision_model) > 0
    assert 0 <= PolicyLLM.decision_temperature <= 2
    print("[PASS] PolicyLLM loads correctly")


def test_policy_prompts():
    from policy_loader import PolicyPrompts
    assert len(PolicyPrompts.identity) > 100
    assert len(PolicyPrompts.rules) > 100
    assert len(PolicyPrompts.decision_ops) > 100
    assert len(PolicyPrompts.executor_ops) > 50
    assert "AP" in PolicyPrompts.identity or "intelligence" in PolicyPrompts.identity.lower()
    print("[PASS] PolicyPrompts loads and composes correctly")


if __name__ == "__main__":
    test_policy_rules()
    test_policy_permissions()
    test_policy_capabilities()
    test_policy_fallbacks()
    test_policy_verification()
    test_policy_supervisor()
    test_policy_content_safety()
    test_policy_llm()
    test_policy_prompts()
    print("\n✅ All policy_loader tests passed!")
