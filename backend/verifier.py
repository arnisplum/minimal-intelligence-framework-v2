"""
Verifier — output quality gate.

Runs after the executor, before the response is sent to the user.
Closes the supervisor loop: Execute → Verify → Accept or Retry.

v1 is pure Python heuristics — no LLM calls, no latency, no cost.
Each check subtracts from a 1.0 base score. Issues are accumulated
as machine-readable codes for logging and retry logic.

All thresholds come from policy.json via PolicyVerification.
"""

from __future__ import annotations

import logging

from schemas import (
    ConstraintResult,
    DecisionMode,
    DecisionResult,
    ExecutionResult,
    VerificationResult,
)

logger = logging.getLogger(__name__)


async def verify(
    decision: DecisionResult,
    constraint: ConstraintResult,
    execution: ExecutionResult,
) -> VerificationResult:
    """Run heuristic quality checks on the pipeline output."""

    from policy_loader import PolicyVerification

    issues: list[str] = []
    score = 1.0

    # Constraint-blocked responses are legitimate — skip penalties
    if not constraint.allowed:
        return VerificationResult(
            passed=True,
            quality_score=1.0,
            issues=[],
            recommendation="accept",
        )

    if execution.success is False:
        issues.append("execution_not_successful")
        score -= 0.5

    if not execution.output or len(execution.output.strip()) < 10:
        issues.append("empty_or_trivial_output")
        score -= 0.5

    if decision.mode == DecisionMode.TOOL and not execution.capability_used:
        issues.append("tool_mode_no_capability")
        score -= 0.3

    if decision.confidence < PolicyVerification.low_confidence_threshold:
        issues.append("low_decision_confidence")
        score -= 0.2

    if not constraint.allowed and execution.success:
        issues.append("constraint_blocked_but_executed")
        score -= 0.4

    if decision.mode == DecisionMode.CLARIFY and execution.success:
        if not decision.clarification_question:
            issues.append("clarify_mode_no_question")
            score -= 0.3

    if execution.output and len(execution.output.strip()) > 0:
        output_lower = execution.output.strip().lower()
        if output_lower in ("i don't know", "i'm not sure", "n/a", "none"):
            issues.append("non_answer_output")
            score -= 0.3
        failure_phrases = (
            "could not produce a final answer",
            "failed to synthesize",
            "encountered an llm error",
            "no tools are available for the agent loop",
        )
        if any(p in output_lower for p in failure_phrases):
            issues.append("known_failure_phrase_in_output")
            score -= 0.45

    score = max(0.0, min(1.0, score))

    min_score = PolicyVerification.min_quality_score
    if score >= min_score:
        recommendation = "accept"
    elif score >= min_score * 0.6:
        recommendation = "retry"
    else:
        recommendation = "escalate"

    result = VerificationResult(
        passed=len(issues) == 0,
        quality_score=round(score, 2),
        issues=issues,
        recommendation=recommendation,
    )

    if issues:
        logger.info(
            "Verification: score=%.2f recommendation=%s issues=%s",
            result.quality_score, result.recommendation, result.issues,
        )

    return result
