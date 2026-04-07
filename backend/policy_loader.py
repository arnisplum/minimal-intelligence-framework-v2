"""
Policy Loader — the single gateway between policy.json and running code.

Every governance default lives in policy.json.
This module reads it once at import time and exposes typed, validated objects.
Code modules never define their own governance defaults — they read from here.

If policy.json is missing or malformed, the system refuses to start
rather than silently falling back to hidden defaults.

Profile support (Phase 3):
    Set AP_POLICY_PROFILE env var to load an override file on top of policy.json.
    e.g. AP_POLICY_PROFILE=local  → merges policy.local.json over policy.json
         AP_POLICY_PROFILE=offline → merges policy.offline.json over policy.json
    No env var = default policy.json only.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from schemas import DecisionMode

logger = logging.getLogger(__name__)

_POLICY_DIR = Path(__file__).parent
_POLICY_PATH = _POLICY_DIR / "policy.json"
_PROMPTS_DIR = _POLICY_DIR / "prompts"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge override into base. Override values win."""
    merged = base.copy()
    for key, val in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(val, dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


def _load_policy() -> dict[str, Any]:
    if not _POLICY_PATH.exists():
        raise FileNotFoundError(
            f"policy.json not found at {_POLICY_PATH}. "
            "The system cannot start without an explicit policy file."
        )
    with _POLICY_PATH.open() as f:
        base = json.load(f)

    profile = os.environ.get("AP_POLICY_PROFILE")
    if not profile:
        return base

    profile_path = _POLICY_DIR / f"policy.{profile}.json"
    if not profile_path.exists():
        raise FileNotFoundError(
            f"Policy profile '{profile}' requested via AP_POLICY_PROFILE "
            f"but {profile_path} not found."
        )
    with profile_path.open() as f:
        override = json.load(f)

    merged = _deep_merge(base, override)
    logger.info("Policy profile '%s' loaded — merged %s over policy.json", profile, profile_path.name)
    return merged


def _val(section: dict[str, Any], key: str) -> Any:
    """Extract the 'value' field from a policy entry, or return the entry
    directly if it's a simple {enabled: ..., reason: ...} capability block."""
    entry = section[key]
    if isinstance(entry, dict) and "value" in entry:
        return entry["value"]
    return entry


def _load_prompt(filename: str) -> str:
    path = _PROMPTS_DIR / filename
    if not path.exists():
        raise FileNotFoundError(
            f"Prompt file not found: {path}. "
            "System prompts must be explicit and reviewable."
        )
    return path.read_text(encoding="utf-8").strip()


_policy = _load_policy()


# ---------------------------------------------------------------------------
# System Rules (R)
# ---------------------------------------------------------------------------

class PolicyRules:
    """Typed access to system_rules from policy.json."""

    _section = _policy["system_rules"]

    no_fabricated_tool_results: bool = _val(_section, "no_fabricated_tool_results")
    max_tool_retries: int = _val(_section, "max_tool_retries")
    max_plan_steps: int = _val(_section, "max_plan_steps")
    allow_uncontrolled_loops: bool = _val(_section, "allow_uncontrolled_loops")
    require_reason_in_output: bool = _val(_section, "require_reason_in_output")


# ---------------------------------------------------------------------------
# Retrieval (memory → M static_context)
# ---------------------------------------------------------------------------

class PolicyRetrieval:
    """Typed access to retrieval section from policy.json."""

    _section: dict[str, Any] = _policy.get("retrieval", {})

    always_include_runtime_line: bool = (
        bool(_val(_section, "always_include_runtime_line"))
        if _section.get("always_include_runtime_line") is not None
        else True
    )
    runtime_detail_max_chars: int = int(
        _val(_section, "runtime_detail_max_chars")
        if _section.get("runtime_detail_max_chars") is not None
        else 2600
    )
    _triggers_raw = (
        _val(_section, "system_context_triggers")
        if _section.get("system_context_triggers") is not None
        else []
    )
    if not isinstance(_triggers_raw, list):
        _triggers_raw = []
    system_context_triggers: frozenset[str] = frozenset(
        str(x).lower() for x in _triggers_raw if isinstance(x, str) and x.strip()
    )


# ---------------------------------------------------------------------------
# Permissions (P)
# ---------------------------------------------------------------------------

class PolicyPermissions:
    """Typed access to permissions from policy.json."""

    _section = _policy["permissions"]

    approval_required: frozenset[str] = frozenset(_val(_section, "approval_required"))
    inform_after: frozenset[str] = frozenset(_val(_section, "inform_after"))
    session_grant: frozenset[str] = frozenset(_val(_section, "session_grant")) if "session_grant" in _section else frozenset()
    blocked_modes: frozenset[str] = frozenset(_val(_section, "blocked_modes"))
    agent_mode_required: frozenset[str] = frozenset(_val(_section, "agent_mode_required"))


# ---------------------------------------------------------------------------
# Capabilities (A)
# ---------------------------------------------------------------------------

class PolicyCapabilities:
    """Typed access to capabilities from policy.json."""

    _section = _policy["capabilities"]

    @classmethod
    def is_enabled(cls, family: str) -> bool:
        entry = cls._section.get(family)
        if entry is None:
            return False
        if isinstance(entry, dict):
            return bool(entry.get("enabled", False))
        return bool(entry)

    @classmethod
    def all_entries(cls) -> dict[str, bool]:
        result = {}
        for key, entry in cls._section.items():
            if key.startswith("_"):
                continue
            if isinstance(entry, dict):
                result[key] = bool(entry.get("enabled", False))
            else:
                result[key] = bool(entry)
        return result


# ---------------------------------------------------------------------------
# Fallback Behavior
# ---------------------------------------------------------------------------

def _resolve_fallback_mode(name: str) -> DecisionMode:
    raw = _val(_policy["fallback_behavior"], name)
    try:
        return DecisionMode(raw)
    except ValueError:
        raise ValueError(
            f"Invalid fallback mode '{raw}' for '{name}' in policy.json. "
            f"Must be one of: {[m.value for m in DecisionMode]}"
        )


class PolicyFallbacks:
    """Typed access to fallback_behavior from policy.json."""

    on_blocked_mode: DecisionMode = _resolve_fallback_mode("on_blocked_mode")
    on_unavailable_capability: DecisionMode = _resolve_fallback_mode("on_unavailable_capability")
    on_decision_error: DecisionMode = _resolve_fallback_mode("on_decision_error")
    on_unresolved_tool: DecisionMode = _resolve_fallback_mode("on_unresolved_tool")
    on_unknown_mode_value: DecisionMode = _resolve_fallback_mode("on_unknown_mode_value")


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

class PolicyVerification:
    """Typed access to verification settings from policy.json."""

    _section = _policy["verification"]

    enabled: bool = _val(_section, "enabled")
    min_quality_score: float = float(_val(_section, "min_quality_score"))
    max_retries: int = int(_val(_section, "max_retries"))
    low_confidence_threshold: float = float(_val(_section, "low_confidence_threshold"))
    escalation_action: str = _val(_section, "escalation_action")


# ---------------------------------------------------------------------------
# Supervisor (Phase 5)
# ---------------------------------------------------------------------------

def _supervisor_int(
    section: dict[str, Any], new_key: str, legacy_key: str, default: int,
) -> int:
    if new_key in section:
        return int(_val(section, new_key))
    if legacy_key in section:
        return int(_val(section, legacy_key))
    return default


_sv = _policy["supervisor"]
_rts_raw = _val(_sv, "recoverable_terminal_substrings") if "recoverable_terminal_substrings" in _sv else None
if isinstance(_rts_raw, list):
    _recoverable_terminal_substrings: tuple[str, ...] = tuple(str(x) for x in _rts_raw)
elif _rts_raw is not None:
    _recoverable_terminal_substrings = (str(_rts_raw),)
else:
    _recoverable_terminal_substrings = (
        "py_compile", "pytest", "ruff ", "mypy", "compileall", "flake8",
    )


class PolicySupervisor:
    """Typed access to supervisor settings from policy.json."""

    _section = _policy["supervisor"]

    enabled: bool = _val(_section, "enabled")
    max_subtasks: int = int(_val(_section, "max_subtasks"))
    max_retries_per_subtask: int = int(_val(_section, "max_retries_per_subtask"))
    max_total_iterations: int = int(_val(_section, "max_total_iterations"))
    require_approval: bool = _val(_section, "require_approval_before_execute")
    terminal_timeout: int = int(_val(_section, "terminal_timeout"))
    parallel_subtasks: bool = _val(_section, "parallel_subtasks")
    replan_on_failure: bool = _val(_section, "replan_on_failure") if "replan_on_failure" in _section else False
    max_replans_on_failure: int = _supervisor_int(
        _section, "max_replans_on_failure", "max_replans", 2,
    )
    max_replans_checkpoint: int = _supervisor_int(
        _section, "max_replans_checkpoint", "max_replans", 2,
    )
    max_replans: int = max_replans_on_failure
    discovery_checkpoint: bool = _val(_section, "discovery_checkpoint") if "discovery_checkpoint" in _section else True
    recovery_replan_enabled: bool = (
        _val(_section, "recovery_replan_enabled")
        if "recovery_replan_enabled" in _section
        else True
    )
    recoverable_terminal_substrings: tuple[str, ...] = _recoverable_terminal_substrings
    milestone_checkpoint_enabled: bool = (
        _val(_section, "milestone_checkpoint_enabled")
        if "milestone_checkpoint_enabled" in _section
        else False
    )
    milestone_every_n_passed_steps: int = int(
        _val(_section, "milestone_every_n_passed_steps"),
    ) if "milestone_every_n_passed_steps" in _section else 0


# ---------------------------------------------------------------------------
# Agent Loop (Phase 8A)
# ---------------------------------------------------------------------------

class PolicyAgentLoop:
    """Typed access to agent_loop settings from policy.json."""

    _section = _policy.get("agent_loop", {})

    enabled: bool = _val(_section, "enabled") if "enabled" in _section else False
    max_iterations: int = int(_val(_section, "max_iterations")) if "max_iterations" in _section else 10
    max_tool_calls: int = int(_val(_section, "max_tool_calls")) if "max_tool_calls" in _section else 8
    timeout_seconds: int = int(_val(_section, "timeout_seconds")) if "timeout_seconds" in _section else 120


# ---------------------------------------------------------------------------
# Cost Tracking (Phase 8F)
# ---------------------------------------------------------------------------

class PolicyCostTracking:
    """Typed access to cost_tracking settings from policy.json."""

    _section = _policy.get("cost_tracking", {})

    enabled: bool = _val(_section, "enabled") if "enabled" in _section else False
    pricing: dict[str, dict[str, float]] = _section.get("pricing", {})
    warn_at_tokens: int = int(_val(_section, "warn_at_tokens")) if "warn_at_tokens" in _section else 30000
    max_tokens_per_request: int = int(_val(_section, "max_tokens_per_request")) if "max_tokens_per_request" in _section else 80000


# ---------------------------------------------------------------------------
# Repo index (local agent tools — code.repo_snapshot / code.refresh_index)
# ---------------------------------------------------------------------------

class PolicyRepoIndex:
    """Caps for cached repo overview under ~/.ap/memory/code (or AP_CODE_INDEX_ROOT)."""

    _section = _policy.get("repo_index", {})

    default_max_metadata_files: int = int(
        _val(_section, "default_max_metadata_files"),
    ) if "default_max_metadata_files" in _section else 25
    snapshot_summary_max_chars: int = int(
        _val(_section, "snapshot_summary_max_chars"),
    ) if "snapshot_summary_max_chars" in _section else 6000
    snapshot_full_max_chars: int = int(
        _val(_section, "snapshot_full_max_chars"),
    ) if "snapshot_full_max_chars" in _section else 28000


# ---------------------------------------------------------------------------
# Obsidian (Phase 9)
# ---------------------------------------------------------------------------

class PolicyObsidian:
    """Typed access to obsidian section from policy.json."""

    _section: dict[str, Any] = _policy.get("obsidian", {})

    @classmethod
    def vault_path(cls) -> str | None:
        raw = cls._section.get("vault_path")
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            return None
        return str(raw).strip()


# ---------------------------------------------------------------------------
# Content Safety (Phase 6E)
# ---------------------------------------------------------------------------

class PolicyContentSafety:
    """Typed access to content_safety from policy.json."""

    _section = _policy.get("content_safety", {})

    enabled: bool = _val(_section, "enabled") if "enabled" in _section else True
    action: str = _val(_section, "action") if "action" in _section else "block"


# ---------------------------------------------------------------------------
# LLM Parameters
# ---------------------------------------------------------------------------

class PolicyLLM:
    """Typed access to llm_parameters from policy.json.

    All model names and endpoints are configurable here.
    To switch to Ollama: set llm_base_url to "http://localhost:11434/v1"
    and change model names to Ollama model tags.
    """

    _section = _policy["llm_parameters"]

    decision_temperature: float = _val(_section, "decision_temperature")
    executor_temperature: float = _val(_section, "executor_temperature")
    memory_temperature: float = _val(_section, "memory_temperature")
    decision_model: str = _val(_section, "decision_model")
    memory_model: str = _val(_section, "memory_model")
    llm_base_url: str | None = _val(_section, "llm_base_url")
    memory_base_url: str | None = _val(_section, "memory_base_url")
    memory_timeout: float = float(_val(_section, "memory_timeout"))
    classifier_model: str = _val(_section, "classifier_model")
    classifier_base_url: str | None = _val(_section, "classifier_base_url")
    computer_use_dashscope_vision_model: str = _val(
        _section, "computer_use_dashscope_vision_model"
    )
    computer_use_default_monitor: int = int(_val(_section, "computer_use_default_monitor"))


# ---------------------------------------------------------------------------
# Named LLM providers (request-scoped llm_provider)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LLMProviderRouteSpec:
    """Static route definition from policy llm_providers.<id>."""

    provider_id: str
    llm_base_url: str | None
    decision_model: str
    api_key_env: str
    executor_model: str | None = None
    planner_model: str | None = None
    thinking: bool = False


def list_llm_provider_ids() -> list[str]:
    """Sorted provider ids defined under policy llm_providers (excludes _comment and non-dict entries)."""
    section: dict[str, Any] = _policy.get("llm_providers") or {}
    ids: list[str] = []
    for key, val in section.items():
        if key.startswith("_"):
            continue
        if not isinstance(val, dict):
            continue
        if "llm_base_url" not in val or "decision_model" not in val or "api_key_env" not in val:
            continue
        ids.append(key)
    return sorted(ids)


def get_llm_provider_spec(provider_id: str) -> LLMProviderRouteSpec | None:
    """Return the route spec for provider_id, or None if unknown or malformed."""
    section: dict[str, Any] = _policy.get("llm_providers") or {}
    raw = section.get(provider_id)
    if not isinstance(raw, dict):
        return None
    try:
        base = raw.get("llm_base_url")
        model = raw["decision_model"]
        env = str(raw["api_key_env"]).lower()
    except (KeyError, TypeError):
        return None
    if env not in ("openai", "dashscope"):
        logger.warning("llm_providers.%s: invalid api_key_env %r", provider_id, raw.get("api_key_env"))
        return None
    if not isinstance(model, str) or not model.strip():
        return None
    base_url: str | None
    if base is None or base == "":
        base_url = None
    elif isinstance(base, str):
        base_url = base.strip() or None
    else:
        return None
    executor_model = raw.get("executor_model")
    if isinstance(executor_model, str) and executor_model.strip():
        executor_model = executor_model.strip()
    else:
        executor_model = None

    planner_model = raw.get("planner_model")
    if isinstance(planner_model, str) and planner_model.strip():
        planner_model = planner_model.strip()
    else:
        planner_model = None

    thinking = bool(raw.get("thinking", False))

    return LLMProviderRouteSpec(
        provider_id=provider_id,
        llm_base_url=base_url,
        decision_model=model.strip(),
        api_key_env=env,
        executor_model=executor_model,
        planner_model=planner_model,
        thinking=thinking,
    )


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

def _compose_prompt(*filenames: str) -> str:
    """Load and concatenate multiple prompt files with double-newline separators."""
    return "\n\n".join(_load_prompt(f) for f in filenames)


class PolicyPrompts:
    """Loads system prompts from the prompts/ directory.

    Prompts are split into pipes for clear LLM message boundaries and
    prefix-based prompt caching (identity + rules are identical across
    decision and executor calls, so the prefix cache hits every time).

    Pipe layout:
        [system] identity  — who AP is (core_identity + user_profile)
        [system] rules     — how AP operates (memory_contract + self_knowledge)
        [system] *_ops     — layer-specific operational instructions

    planner_system remains a composed single string because the planner
    uses a different subset (identity + planner_ops only, no rules).
    """

    identity: str = _compose_prompt("core_identity.md", "user_profile.md")
    rules: str = _compose_prompt("memory_contract.md", "self_knowledge.md")

    decision_ops: str = _load_prompt("decision_system.md")
    executor_ops: str = _load_prompt("executor_system.md")
    agent_loop_ops: str = _load_prompt("agent_loop_system.md")

    planner_system: str = _compose_prompt(
        "core_identity.md", "planner_system.md",
    )
