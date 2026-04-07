"""
Brain — main orchestration layer.

Wires the core layers into a single pipeline:

    understand  →  decide  →  constrain  →  execute  →  verify  →  remember

Full formula:
    Output = Verify( Execute( Constrain( Decision(M, T, W, G), R, P, A ) ) )

The brain:
    1. Updates task frame with current request
    2. Retrieves relevant memory (M_relevant)
    3. Builds the FormulaContext (M, T, W, G)
    4. Passes it to the Decision layer  → DecisionResult
    5. Passes that to the Constraint layer  → ConstraintResult
    6. Passes both to the Execution layer  → ExecutionResult
    7. Verifies output quality  → VerificationResult (retry if needed)
    8. Feeds the result to the memory engine (observe → classify → route)
    9. Returns a PipelineTrace so every step is inspectable

Architecture:
    process(request)            — non-streaming entry (returns PipelineTrace)
    process_stream(request)     — streaming entry (yields SSE, returns PipelineTrace via channel)
    _run_pipeline(request, ch)  — single shared core; channel=None for non-streaming
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from typing import Any

from schemas import (
    ExecutionResult,
    FormulaContext,
    PipelineTrace,
    TaskRequest,
    VerificationResult,
)
from decision import decide
from constraint import constrain
from executor import execute
from verifier import verify
from memory import update_task_frame, observe_and_process
from memory.retrieval.retriever import retrieve_split
from pipeline_channel import PipelineChannel

logger = logging.getLogger(__name__)


def _attachment_context_note(metadata: dict[str, Any]) -> str:
    """Short block appended to M so Decision / executor see what was uploaded."""
    refs = metadata.get("attachments")
    if isinstance(refs, list) and refs:
        lines: list[str] = []
        for r in refs:
            if not isinstance(r, dict):
                continue
            fn = r.get("filename") or r.get("original_filename") or "file"
            mid = r.get("id", "?")
            mt = r.get("mime_type", "")
            lines.append(f"- {fn} ({mt}) [attachment_id={mid}]")
        return "\n\n[User attached files]\n" + "\n".join(lines)
    ids = metadata.get("attachment_ids")
    if isinstance(ids, list) and ids:
        tail = ", ".join(str(i) for i in ids[:24])
        if len(ids) > 24:
            tail += ", …"
        return f"\n\n[User attached files: {len(ids)} file(s); ids: {tail}]"
    return ""


# ---------------------------------------------------------------------------
# Public API — thin wrappers that set up transport, then call _run_pipeline
# ---------------------------------------------------------------------------

async def process(request: TaskRequest) -> PipelineTrace:
    """Non-streaming entry. Returns PipelineTrace directly."""
    from llm_client import llm_provider_scope

    with llm_provider_scope(request):
        return await _run_pipeline(request)


async def process_stream(
    request: TaskRequest,
    http_request=None,
) -> AsyncGenerator[str, None]:
    """Streaming entry. Yields SSE events as the pipeline progresses.

    Events emitted:
        init        — trace_id assigned
        stage       — a pipeline stage completed
        token       — streamed LLM token
        reasoning   — streamed Qwen thinking content
        heartbeat   — keepalive during long operations
        output      — the final response text
        done        — full PipelineTrace
        error       — something went wrong
    """
    from llm_client import llm_provider_scope

    with llm_provider_scope(request):
        channel = PipelineChannel()
        channel.start_heartbeat()

        disconnect_task = None
        if http_request is not None:
            disconnect_task = asyncio.create_task(
                _watch_disconnect(http_request, channel)
            )

        pipeline_task = asyncio.create_task(
            _run_pipeline(request, channel=channel)
        )

        try:
            async for event in channel.events():
                yield _sse(event["event"], event)

            trace = await pipeline_task

            yield _sse("done", trace.model_dump())
        except Exception as exc:
            logger.exception("Streaming pipeline error")
            yield _sse("error", {"message": str(exc)})
        finally:
            channel.stop_heartbeat()
            if disconnect_task and not disconnect_task.done():
                disconnect_task.cancel()


# ---------------------------------------------------------------------------
# Shared pipeline core — ONE implementation for both streaming and non-streaming
# ---------------------------------------------------------------------------

async def _run_pipeline(
    request: TaskRequest,
    channel: PipelineChannel | None = None,
) -> PipelineTrace:
    """Run a single request through the full pipeline.

    When channel is provided, emits stage/output events for SSE streaming.
    When channel is None, runs silently (non-streaming mode).
    Returns a PipelineTrace in both cases.
    """
    t_start = time.perf_counter()
    timing: dict[str, float] = {}

    session_id = request.session_id or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    project = request.project or "default"

    from memory.mem_config import ensure_project
    ensure_project(project)

    # ------------------------------------------------------------------
    # Step 0 — Understand: build formula inputs (M, T, W, G)
    # ------------------------------------------------------------------
    update_task_frame(
        task=request.user_input,
        project=project,
        why=request.metadata.get("why", ""),
        goal=request.metadata.get("goal", ""),
    )

    t0 = time.perf_counter()
    retrieval = await retrieve_split(
        task=request.user_input,
        session_id=session_id,
        project=project,
    )
    timing["retrieval"] = round((time.perf_counter() - t0) * 1000, 1)
    await _emit(channel, "stage", {
        "stage": "retrieval",
        "has_memory": bool(retrieval.static_context),
        "timing_ms": timing["retrieval"],
    })

    trace_id = request.metadata.get("trace_id", "") or uuid.uuid4().hex[:12]
    await _emit(channel, "init", {"trace_id": trace_id})

    from token_tracker import create_tracker
    from policy_loader import PolicyCostTracking
    tracker = create_tracker() if PolicyCostTracking.enabled else None

    attachment_note = _attachment_context_note(request.metadata or {})
    ctx = FormulaContext(
        memory=retrieval.static_context + attachment_note,
        recent_turns=retrieval.recent_turns,
        task=request.user_input,
        why=request.metadata.get("why", ""),
        goal=request.metadata.get("goal", ""),
        agent_mode=request.agent_mode,
        session_id=session_id,
        project=project,
        project_dir=request.metadata.get("project_dir", ""),
        trace_id=trace_id,
        token_tracker=tracker,
    )

    logger.info("[%s] Pipeline start — task: %s", trace_id, ctx.task[:120])

    # ------------------------------------------------------------------
    # Step 1 — Decision(M, T, W, G)
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    decision_result = await decide(ctx)
    timing["decision"] = round((time.perf_counter() - t0) * 1000, 1)
    await _emit(channel, "stage", {
        "stage": "decision",
        "mode": decision_result.mode.value,
        "confidence": decision_result.confidence,
        "reason": decision_result.reason,
        "preferred_capability": decision_result.preferred_capability,
        "timing_ms": timing["decision"],
    })

    # ------------------------------------------------------------------
    # Step 2 — Constrain(Decision, R, P, A)
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    from project_capabilities import capability_registry_for_project

    constraint_result = constrain(
        decision_result,
        agent_mode=request.agent_mode,
        user_input=request.user_input,
        capabilities=capability_registry_for_project(project),
    )
    timing["constraint"] = round((time.perf_counter() - t0) * 1000, 1)
    await _emit(channel, "stage", {
        "stage": "constraint",
        "allowed": constraint_result.allowed,
        "reason": constraint_result.reason,
        "content_safety_flag": constraint_result.content_safety_flag,
        "agent_mode_needed": constraint_result.agent_mode_needed,
        "timing_ms": timing["constraint"],
    })

    # ------------------------------------------------------------------
    # Step 3 — Execute(Constrain(Decision(...)))
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    execution_result = await execute(
        ctx, decision_result, constraint_result, channel=channel,
    )
    timing["execution"] = round((time.perf_counter() - t0) * 1000, 1)

    await _emit(channel, "stage", {
        "stage": "execution",
        "success": execution_result.success,
        "mode_used": execution_result.mode_used.value,
        "capability_used": execution_result.capability_used,
        "timing_ms": timing["execution"],
        "metadata": execution_result.metadata or {},
    })

    await _emit(channel, "output", {"text": execution_result.output})

    # ------------------------------------------------------------------
    # Step 4 — Verify(Execute(...))
    # ------------------------------------------------------------------
    from policy_loader import PolicyRules, PolicyVerification

    verification_result = None

    if PolicyVerification.enabled:
        t0 = time.perf_counter()
        verification_result = await verify(
            decision_result, constraint_result, execution_result,
        )
        timing["verification"] = round((time.perf_counter() - t0) * 1000, 1)

        max_verify_retries = PolicyVerification.max_retries
        if not PolicyRules.allow_uncontrolled_loops:
            max_verify_retries = min(max_verify_retries, 5)

        retries = 0
        while (
            verification_result.recommendation == "retry"
            and retries < max_verify_retries
        ):
            retries += 1
            logger.info(
                "Verification retry %d/%d — issues=%s score=%.2f",
                retries, PolicyVerification.max_retries,
                verification_result.issues, verification_result.quality_score,
            )
            t0 = time.perf_counter()
            execution_result = await execute(
                ctx, decision_result, constraint_result, channel=channel,
            )
            timing[f"execution_retry_{retries}"] = round(
                (time.perf_counter() - t0) * 1000, 1,
            )

            t0 = time.perf_counter()
            verification_result = await verify(
                decision_result, constraint_result, execution_result,
            )
            timing[f"verification_retry_{retries}"] = round(
                (time.perf_counter() - t0) * 1000, 1,
            )

            await _emit(channel, "output", {"text": execution_result.output})

        if verification_result.recommendation == "escalate":
            logger.warning(
                "Verification escalated — score=%.2f issues=%s action=%s",
                verification_result.quality_score,
                verification_result.issues,
                PolicyVerification.escalation_action,
            )
            execution_result = _apply_escalation(
                execution_result, verification_result,
                PolicyVerification.escalation_action,
            )
            await _emit(channel, "output", {"text": execution_result.output})

        await _emit(channel, "stage", {
            "stage": "verification",
            "passed": verification_result.passed,
            "quality_score": verification_result.quality_score,
            "issues": verification_result.issues,
            "timing_ms": timing.get("verification", 0),
        })

    timing["total"] = round((time.perf_counter() - t_start) * 1000, 1)

    # ------------------------------------------------------------------
    # Assemble full trace
    # ------------------------------------------------------------------
    trace = PipelineTrace(
        request=request,
        context=ctx,
        decision=decision_result,
        constraint=constraint_result,
        execution=execution_result,
        verification=verification_result,
        timing_ms=timing,
        token_usage=tracker.snapshot() if tracker else {},
    )

    logger.info(
        "[%s] Pipeline done — mode=%s success=%s verification=%s timing=%s tokens=%s",
        trace_id,
        execution_result.mode_used.value,
        execution_result.success,
        verification_result.recommendation if verification_result else "disabled",
        timing,
        tracker.total_tokens if tracker else 0,
    )

    import request_store
    request_store.save(trace_id, trace.model_dump())

    # ------------------------------------------------------------------
    # Step 5 — Remember: memory pipeline runs in background.
    # The user gets their response immediately; memory housekeeping
    # (classify, compress, promote) does not block the HTTP response.
    # ------------------------------------------------------------------
    from task_pool import memory_pool
    memory_pool.submit(_safe_observe(
        user_input=request.user_input,
        session_id=session_id,
        intent_summary=decision_result.intent_summary,
        mode_used=decision_result.mode.value,
        capability_used=execution_result.capability_used,
        ai_output=_observe_ai_output(request, execution_result.output),
        success=execution_result.success,
        confidence=decision_result.confidence,
        project=project,
    ))

    if channel:
        await channel.close()

    return trace


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _emit(
    channel: PipelineChannel | None, event_type: str, data: dict[str, Any],
) -> None:
    """Conditionally push an event — no-op when channel is None."""
    if channel is not None:
        await channel.emit(event_type, data)


def _sse(event: str, data: dict) -> str:
    """Format a single SSE message."""
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def _watch_disconnect(http_request, channel: PipelineChannel) -> None:
    """Poll for client disconnect and cancel the pipeline channel."""
    while not channel.is_closed:
        if await http_request.is_disconnected():
            logger.info("Client disconnected — cancelling pipeline")
            channel.cancel()
            break
        await asyncio.sleep(0.5)


def _observe_ai_output(request: TaskRequest, execution_output: str) -> str:
    """Full execution text for memory; Discord requests also log short line."""
    if request.metadata.get("source") == "discord":
        from discord_snippet import ai_output_with_discord_short
        return ai_output_with_discord_short(execution_output)
    return execution_output


def _apply_escalation(
    execution: ExecutionResult,
    verification: VerificationResult,
    action: str,
) -> ExecutionResult:
    """Replace the execution output based on the policy escalation action."""
    issues_str = ", ".join(verification.issues) if verification.issues else "quality below threshold"

    if action == "clarify":
        return ExecutionResult(
            success=False,
            output=(
                "I produced a response but it didn't pass quality checks "
                f"(score: {verification.quality_score}, issues: {issues_str}).\n\n"
                "Could you rephrase or provide more context so I can give a better answer?"
            ),
            mode_used=execution.mode_used,
            capability_used=execution.capability_used,
            metadata={
                **(execution.metadata or {}),
                "escalation_applied": action,
                "quality_score": verification.quality_score,
                "issues": verification.issues,
            },
        )

    if action == "fail":
        return ExecutionResult(
            success=False,
            output=(
                f"Response did not meet quality standards "
                f"(score: {verification.quality_score}, issues: {issues_str})."
            ),
            mode_used=execution.mode_used,
            capability_used=execution.capability_used,
            metadata={
                **(execution.metadata or {}),
                "escalation_applied": action,
                "quality_score": verification.quality_score,
                "issues": verification.issues,
            },
        )

    logger.warning("Unknown escalation_action '%s' — passing original output through", action)
    return execution


async def _safe_observe(**kwargs: object) -> None:
    """Wrapper so background memory tasks never crash the event loop."""
    try:
        await observe_and_process(**kwargs)  # type: ignore[arg-type]
    except Exception:
        logger.exception("Background memory pipeline failed — non-fatal")
