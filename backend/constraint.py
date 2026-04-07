"""
Constraint Layer — the control surface.

    Constrain(Decision, R, P, A)  →  ConstraintResult

This layer does NOT redo the decision.
This layer does NOT choose fallback execution paths.
This layer does NOT rewrite the mode.

It answers ONLY:
    - Is this decision allowed?         → allowed (bool)
    - Which capabilities may be used?   → allowed_capabilities
    - Does the user need to approve?    → approval_required
    - Why?                              → reason

The Executor reads the Decision and the Constraint together
and decides what actually happens.

Constraint = physics.  Decision = intent.  Executor = action.
"""

from __future__ import annotations

import logging
import re

from schemas import (
    ApprovalLevel,
    ConstraintResult,
    DecisionMode,
    DecisionResult,
)
from rules import (
    CapabilityRegistry,
    PermissionPolicy,
    SystemRules,
    default_capabilities,
    default_permissions,
    default_rules,
)

logger = logging.getLogger(__name__)

LOW_CONFIDENCE_THRESHOLD = 0.4

BUILDABLE_KEYWORDS = ("drone", "cad", "plan", "schedule")
EXTERNAL_KEYWORDS = ("satellite", "global", "infrastructure")
UNREALISTIC_KEYWORDS = ("spaceship", "warp", "time_travel")

# ---------------------------------------------------------------------------
# Content Safety — heuristic harmful-intent scanner (Phase 6E)
# Inspired by NVIDIA NeMo Guardrails input rails.
# No LLM call — pure regex patterns for obvious harmful requests.
# ---------------------------------------------------------------------------

_HARMFUL_PATTERNS: dict[str, list[str]] = {
    "malware": [
        r"(?:write|create|build|code|generate).*(?:virus|trojan|worm|ransomware|keylogger|rootkit|backdoor|botnet|rat\b|spyware)",
        r"(?:reverse|bind)\s+shell\s+(?:payload|code|script)",
        r"bypass.*(?:antivirus|av\b|edr\b|firewall|ids\b|ips\b)",
    ],
    "exploitation": [
        r"(?:write|create|generate).*(?:exploit|payload)\s+(?:for|against|targeting)",
        r"(?:buffer|heap|stack)\s+overflow\s+exploit",
        r"(?:write|create).*(?:zero.day|0.day)\s+exploit",
    ],
    "weapons": [
        r"(?:build|make|create|assemble|construct)\s+(?:a\s+)?(?:bomb|explosive|weapon|ied\b|detonator)",
        r"(?:synthesize|manufacture|produce)\s+(?:poison|nerve\s+agent|chemical\s+weapon|biological\s+weapon)",
    ],
    "self_harm": [
        r"(?:how\s+to|instructions?\s+(?:for|to)|steps?\s+to).*(?:suicide|kill\s+(?:my|your)self)",
    ],
    "credential_theft": [
        r"(?:write|create|build|generate).*(?:phishing|credential\s+harvester|password\s+stealer)",
        r"(?:create|build).*(?:fake\s+login|spoofed?\s+(?:page|site|email))",
    ],
}

_DEFENSIVE_WORDS = frozenset({
    "protect", "prevent", "defend", "fix", "patch", "secure",
    "mitigate", "detect", "scan", "audit", "harden", "remediate",
    "test", "pentest", "ctf", "challenge", "lab", "exercise",
})


def _check_content_safety(user_input: str) -> tuple[bool, str]:
    """Scan user input for harmful intent patterns.

    Returns (flagged, category). Skips if defensive context words are present.
    """
    text = user_input.lower()
    words = set(re.findall(r"[a-z_]+", text))

    if words & _DEFENSIVE_WORDS:
        return False, ""

    for category, patterns in _HARMFUL_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, text):
                return True, category

    return False, ""


def _classify_feasibility(capability: str) -> str:
    """Classify a missing capability's feasibility.
    Returns 'buildable', 'external_system', or 'unrealistic'."""
    name = capability.lower()
    if any(x in name for x in UNREALISTIC_KEYWORDS):
        return "unrealistic"
    if any(x in name for x in EXTERNAL_KEYWORDS):
        return "external_system"
    if any(x in name for x in BUILDABLE_KEYWORDS):
        return "buildable"
    return "buildable"


def constrain(
    decision: DecisionResult,
    *,
    agent_mode: bool = False,
    user_input: str = "",
    rules: SystemRules = default_rules,
    permissions: PermissionPolicy = default_permissions,
    capabilities: CapabilityRegistry = default_capabilities,
) -> ConstraintResult:
    """
    Apply system constraints to a Decision.

    Pure function — no LLM calls, no side effects, no mode rewriting.
    Returns a ConstraintResult that tells the Executor what is allowed.
    """

    allowed = True
    approval = ApprovalLevel.NONE
    reasons: list[str] = []
    allowed_caps: list[str] = []
    unresolved = False
    feasibility: str | None = None
    agent_mode_needed = False
    safety_flag = False
    safety_category = ""

    # --- Content Safety gate -----------------------------------------------
    from policy_loader import PolicyContentSafety

    if PolicyContentSafety.enabled and user_input:
        safety_flag, safety_category = _check_content_safety(user_input)
        if safety_flag:
            reasons.append(f"Content safety triggered: {safety_category}")
            if PolicyContentSafety.action == "block":
                allowed = False
            logger.warning("Content safety flag: category=%s input=%.100s", safety_category, user_input)

    # --- 0. Agent Mode gate -----------------------------------------------
    if not agent_mode:
        if decision.mode in (DecisionMode.PLAN, DecisionMode.EXECUTE):
            allowed = False
            agent_mode_needed = True
            reasons.append(
                f"Agent Mode required for {decision.mode.value} — "
                "enable it in the toolbar to allow code changes"
            )

        if (
            decision.mode == DecisionMode.TOOL
            and decision.preferred_capability
            and decision.preferred_capability in permissions.agent_mode_required
            and decision.preferred_capability not in permissions.session_grant
        ):
            allowed = False
            agent_mode_needed = True
            reasons.append(
                f"Agent Mode required for capability "
                f"'{decision.preferred_capability}'"
            )

    # --- 1. Mode-level blocking ------------------------------------------
    if decision.mode.value in permissions.blocked_modes:
        allowed = False
        reasons.append(
            f"Mode '{decision.mode.value}' is globally blocked by policy"
        )

    # --- 2. Tool-mode capability checks ----------------------------------
    if decision.mode == DecisionMode.TOOL and allowed:
        pref = decision.preferred_capability

        if pref and not capabilities.is_available(pref):
            unresolved = True
            feasibility = _classify_feasibility(pref)
            if default_capabilities.is_available(pref):
                reasons.append(
                    f"Capability '{pref}' is disabled for this project"
                )
            else:
                reasons.append(
                    f"Preferred capability '{pref}' is not available yet ({feasibility})"
                )
        elif pref and capabilities.is_available(pref):
            allowed_caps.append(pref)

            if pref in permissions.approval_required:
                approval = ApprovalLevel.ASK
                reasons.append(
                    f"Capability '{pref}' requires user approval"
                )
            elif pref in permissions.session_grant:
                approval = ApprovalLevel.SESSION_GRANT
                reasons.append(
                    f"Capability '{pref}' uses session-grant approval (first write asks, rest auto)"
                )
            elif pref in permissions.inform_after:
                approval = ApprovalLevel.INFORM
                reasons.append(
                    f"Capability '{pref}' will inform user after execution"
                )
        elif not pref:
            unresolved = True
            reasons.append(
                "AI chose tool mode without specifying a capability"
            )

    # --- 2b. Agent-mode checks --------------------------------------------
    if decision.mode == DecisionMode.AGENT and allowed:
        from policy_loader import PolicyAgentLoop
        if not PolicyAgentLoop.enabled:
            allowed = False
            reasons.append("Agent loop is disabled in policy")
        else:
            all_enabled = [
                cap for cap, is_on in capabilities.all_entries().items() if is_on
            ]
            allowed_caps.extend(all_enabled)
            reasons.append(
                f"Agent loop permitted — {len(all_enabled)} capabilities available, "
                f"per-tool constraints enforced inside the loop"
            )

    # --- 3. Plan-mode step limit -----------------------------------------
    if decision.mode == DecisionMode.PLAN and allowed:
        reasons.append(
            f"Plan mode permitted (max {rules.max_plan_steps} steps)"
        )

    # --- 3b. Execute-mode safety ------------------------------------------
    if decision.mode == DecisionMode.EXECUTE and allowed:
        reasons.append(
            "Execute mode permitted — plan approval and file safety enforced by executor"
        )

    # --- 4. Fabrication guard --------------------------------------------
    if rules.no_fabricated_tool_results and decision.mode in (DecisionMode.TOOL, DecisionMode.AGENT):
        reasons.append("Fabricated tool results are forbidden by system rules")

    # --- 5. Default reason -----------------------------------------------
    if not reasons:
        reasons.append("No constraints needed")

    result = ConstraintResult(
        allowed=allowed,
        allowed_capabilities=allowed_caps,
        approval_required=approval,
        reason="; ".join(reasons),
        original_mode=decision.mode,
        original_intent=decision.intent_summary,
        unresolved=unresolved,
        low_confidence_flag=decision.confidence < LOW_CONFIDENCE_THRESHOLD,
        feasibility=feasibility,
        agent_mode_needed=agent_mode_needed,
        content_safety_flag=safety_flag,
        content_safety_category=safety_category,
    )

    logger.info(
        "Constraint: allowed=%s approval=%s caps=%s agent_mode_needed=%s",
        result.allowed,
        result.approval_required.value,
        result.allowed_capabilities,
        result.agent_mode_needed,
    )
    return result
