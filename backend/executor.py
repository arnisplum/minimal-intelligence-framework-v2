"""
Execution Layer — performs the final action.

    Execute( DecisionResult, ConstraintResult, FormulaContext )  →  ExecutionResult

The executor reads:
    - decision.mode   → what the AI wants to do
    - constraint       → whether that is allowed

If the decision is allowed → execute it.
If the decision is blocked → apply policy fallback.

The executor does NOT reinterpret user intent.
The executor NEVER guesses a capability the AI did not choose.
Fallback behavior is defined in policy.json.

    Decision  = intent   (what should be done)
    Constraint = physics  (what is allowed)
    Executor  = action   (what actually happens)
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from config import settings
from llm_client import effective_executor_model, effective_extra_body, get_client
from policy_loader import PolicyFallbacks, PolicyLLM, PolicyPrompts
from schemas import (
    ApprovalLevel,
    ConstraintResult,
    DecisionMode,
    DecisionResult,
    ExecutionResult,
    FormulaContext,
)
from tool_executor import execute_tool
from tool_router import resolve_primary_arg

if TYPE_CHECKING:
    from pipeline_channel import PipelineChannel

logger = logging.getLogger(__name__)

_obsidian_session_grants: set[str] = set()


def grant_obsidian_session(session_id: str) -> None:
    """Mark a session as having obsidian write approval."""
    _obsidian_session_grants.add(session_id)


def has_obsidian_session_grant(session_id: str) -> bool:
    return session_id in _obsidian_session_grants


# ---------------------------------------------------------------------------
# Internal helpers — LLM message building with proper conversation turns
# ---------------------------------------------------------------------------

def _build_llm_client():
    return get_client()


def _build_messages_with_turns(
    identity: str,
    rules: str,
    operations: str,
    static_context: str,
    recent_turns: list[dict[str, Any]],
    user_message: str,
    extra_system: str = "",
) -> list[dict[str, str]]:
    """Build an LLM messages array with pipe-separated system messages.

    Pipe layout (each a separate system message for clarity + prompt caching):
        [system] Pipe 1 — Identity (stable, cached across all calls)
        [system] Pipe 2 — Rules (stable, cached across all calls)
        [system] Pipe 3 — Operations (layer-specific)
        [system] Pipe 3 — Static context (profile, project, compressed memory)
        [system] Pipe 5 — Reality (extra_system: tool results etc., only when present)
        [user/assistant] Pipe 3 — Recent conversation turns
        [user]   Pipe 4 — Current task
    """
    messages: list[dict[str, str]] = [
        {"role": "system", "content": identity},
        {"role": "system", "content": rules},
        {"role": "system", "content": operations},
    ]

    if static_context:
        messages.append({"role": "system", "content": f"Available context:\n{static_context}"})

    if extra_system:
        messages.append({"role": "system", "content": extra_system})

    for turn in recent_turns:
        user_text = turn.get("user_input", "")
        ai_text = turn.get("ai_output", turn.get("output_preview", ""))
        if user_text:
            messages.append({"role": "user", "content": user_text})
        if ai_text:
            messages.append({"role": "assistant", "content": ai_text})

    messages.append({"role": "user", "content": user_message})
    return messages


async def _stream_or_complete(
    client,
    messages: list[dict[str, str]],
    fallback_text: str,
    channel: PipelineChannel | None,
    tracker=None,
    label: str = "",
) -> str:
    """Call the LLM, streaming tokens through the channel when available.

    When channel is None, performs a single blocking call (non-streaming path).
    When channel is present, uses stream=True and emits token events.
    Reasoning content (Qwen thinking) is streamed as 'reasoning' events.
    Returns the complete response text in both cases.
    """
    model_id = effective_executor_model()
    extra = effective_extra_body()
    if channel:
        kwargs: dict[str, Any] = {
            "model": model_id,
            "temperature": PolicyLLM.executor_temperature,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if extra:
            kwargs["extra_body"] = extra
        stream = await client.chat.completions.create(**kwargs)
        full_text = ""
        stream_usage = None
        async for chunk in stream:
            if channel.is_cancelled:
                logger.info("LLM streaming cancelled by client disconnect")
                break
            if chunk.choices:
                delta = chunk.choices[0].delta
                reasoning = getattr(delta, "reasoning_content", None) or ""
                content = delta.content or ""
                if reasoning:
                    await channel.emit("reasoning", {"text": reasoning})
                if content:
                    full_text += content
                    await channel.emit("token", {"text": content})
            if hasattr(chunk, "usage") and chunk.usage is not None:
                stream_usage = chunk.usage
        if tracker and stream_usage:
            tracker.record(stream_usage, model=model_id, label=label or "executor_stream")
        return full_text or fallback_text
    else:
        nkwargs: dict[str, Any] = {
            "model": model_id,
            "temperature": PolicyLLM.executor_temperature,
            "messages": messages,
        }
        if extra:
            nkwargs["extra_body"] = extra
        response = await client.chat.completions.create(**nkwargs)
        if tracker and response.usage:
            tracker.record(response.usage, model=model_id, label=label or "executor")
        return response.choices[0].message.content or fallback_text


async def _generate_direct_answer(
    ctx: FormulaContext, channel: PipelineChannel | None = None,
) -> str:
    """Use the LLM to produce a direct answer.
    System prompt and temperature loaded from policy.json / prompts/."""
    client = _build_llm_client()
    try:
        messages = _build_messages_with_turns(
            identity=PolicyPrompts.identity,
            rules=PolicyPrompts.rules,
            operations=PolicyPrompts.executor_ops,
            static_context=ctx.memory,
            recent_turns=ctx.recent_turns,
            user_message=ctx.task,
        )
        return await _stream_or_complete(
            client, messages, "I wasn't able to generate an answer.", channel,
            tracker=ctx.token_tracker, label="executor_direct",
        )
    except Exception:
        logger.exception("Executor: direct-answer LLM call failed")
        return "I encountered an error while generating a response."


async def _generate_memory_answer(
    ctx: FormulaContext, channel: PipelineChannel | None = None,
) -> str:
    """Use the LLM to answer a question using memory as context."""
    client = _build_llm_client()
    try:
        messages = _build_messages_with_turns(
            identity=PolicyPrompts.identity,
            rules=PolicyPrompts.rules,
            operations=PolicyPrompts.executor_ops,
            static_context=ctx.memory,
            recent_turns=ctx.recent_turns,
            user_message=ctx.task,
        )
        return await _stream_or_complete(
            client, messages, "I wasn't able to recall anything relevant.", channel,
            tracker=ctx.token_tracker, label="executor_memory",
        )
    except Exception:
        logger.exception("Executor: memory-answer LLM call failed")
        return "I encountered an error recalling from memory."


async def _generate_tool_answer(
    ctx: FormulaContext, capability: str, tool_result: str,
    channel: PipelineChannel | None = None,
) -> str:
    """Use the LLM to produce a human-friendly answer from raw tool output."""
    client = _build_llm_client()
    try:
        messages = _build_messages_with_turns(
            identity=PolicyPrompts.identity,
            rules=PolicyPrompts.rules,
            operations=PolicyPrompts.executor_ops,
            static_context=ctx.memory,
            recent_turns=ctx.recent_turns,
            user_message=ctx.task,
            extra_system=(
                f"A tool ({capability}) was called and returned a result.\n\n"
                f"Tool result:\n{tool_result}"
            ),
        )
        return await _stream_or_complete(
            client, messages, tool_result, channel,
            tracker=ctx.token_tracker, label=f"executor_tool_{capability}",
        )
    except Exception:
        logger.exception("Executor: tool-answer LLM call failed")
        return tool_result


# ---------------------------------------------------------------------------
# Fallback handler — applies when constraint blocks the decision
# ---------------------------------------------------------------------------

async def _handle_fallback(
    fallback: DecisionMode,
    ctx: FormulaContext,
    decision: DecisionResult,
    block_reason: str,
    channel: PipelineChannel | None = None,
) -> ExecutionResult:
    """Execute a policy-defined fallback when the original decision was blocked."""

    if fallback == DecisionMode.DIRECT:
        answer = decision.direct_answer or await _generate_direct_answer(ctx, channel)
        return ExecutionResult(
            success=True,
            output=answer,
            mode_used=DecisionMode.DIRECT,
            metadata={
                "fallback_applied": fallback.value,
                "original_mode": decision.mode.value,
                "block_reason": block_reason,
            },
        )

    if fallback == DecisionMode.CLARIFY:
        return ExecutionResult(
            success=True,
            output=(
                f"I wasn't able to proceed with your request.\n"
                f"Reason: {block_reason}\n"
                f"Could you clarify how you'd like me to handle this?"
            ),
            mode_used=DecisionMode.CLARIFY,
            metadata={
                "fallback_applied": fallback.value,
                "original_mode": decision.mode.value,
                "block_reason": block_reason,
            },
        )

    # fallback == "fail" or anything else → report failure
    return ExecutionResult(
        success=False,
        output=f"Request blocked by system policy: {block_reason}",
        mode_used=decision.mode,
        metadata={
            "blocked": True,
            "block_reason": block_reason,
        },
    )


# ---------------------------------------------------------------------------
# Main executor
# ---------------------------------------------------------------------------

async def execute(
    ctx: FormulaContext,
    decision: DecisionResult,
    constraint: ConstraintResult,
    channel: PipelineChannel | None = None,
) -> ExecutionResult:
    """
    Perform the action the AI decided, within what the Constraint allows.

    Reads decision.mode directly — never a rewritten mode from constraint.

    When *channel* is provided, LLM responses are streamed token-by-token
    via channel.emit("token", ...).  The caller (brain._run_pipeline) owns
    the channel lifecycle and is responsible for closing it.
    """
    result = await _execute_inner(ctx, decision, constraint, channel)

    from policy_loader import PolicyRules
    if PolicyRules.require_reason_in_output:
        if result.metadata is None:
            result.metadata = {}
        result.metadata.setdefault("decision_reason", decision.reason)
        result.metadata.setdefault("decision_mode", decision.mode.value)

    return result


async def _execute_inner(
    ctx: FormulaContext,
    decision: DecisionResult,
    constraint: ConstraintResult,
    channel: PipelineChannel | None = None,
) -> ExecutionResult:
    """Core execution logic — separated so execute() can post-process."""

    # --- Agent Mode gate (specific message, no generic fallback) ---------
    if not constraint.allowed and constraint.agent_mode_needed:
        cap = decision.preferred_capability
        action_desc = {
            "filesystem.write": "write files",
            "filesystem.delete": "delete files",
            "filesystem.mkdir": "create directories",
            "system.execute": "execute terminal commands",
            "git.add": "stage git changes",
            "git.commit": "commit changes",
            "git.create_branch": "create branches",
            "git.checkout": "switch branches",
            "git.reset": "reset git state",
        }.get(cap or "", decision.mode.value)
        return ExecutionResult(
            success=False,
            output=(
                f"This action requires **Agent Mode**. "
                f"Enable it in the toolbar to allow me to {action_desc}."
            ),
            mode_used=decision.mode,
            metadata={
                "agent_mode_needed": True,
                "blocked_capability": cap,
                "original_mode": decision.mode.value,
            },
        )

    # --- Decision was blocked by constraint ------------------------------
    if not constraint.allowed:
        fb = _resolve_fallback_for(decision.mode)
        logger.info(
            "Decision mode '%s' blocked — applying fallback '%s'",
            decision.mode.value, fb.value,
        )
        return await _handle_fallback(fb, ctx, decision, constraint.reason, channel)

    # --- Approval gate ---------------------------------------------------
    if constraint.approval_required == ApprovalLevel.ASK:
        return ExecutionResult(
            success=False,
            output=(
                f"This action requires your approval before proceeding.\n"
                f"Capability: {decision.preferred_capability or 'unspecified'}\n"
                f"Reason: {constraint.reason}"
            ),
            mode_used=decision.mode,
            metadata={"awaiting_approval": True},
        )

    # --- Session-grant gate (obsidian writes) ----------------------------
    if constraint.approval_required == ApprovalLevel.SESSION_GRANT:
        session_id = ctx.session_id if hasattr(ctx, "session_id") else ""
        if not session_id or not has_obsidian_session_grant(session_id):
            return ExecutionResult(
                success=False,
                output=(
                    f"I'd like to write to your Obsidian vault.\n"
                    f"Action: {decision.preferred_capability or 'obsidian write'}\n"
                    f"Intent: {decision.intent_summary}\n\n"
                    f"Approve to allow Obsidian writes for this session."
                ),
                mode_used=decision.mode,
                metadata={
                    "session_grant_pending": True,
                    "capability": decision.preferred_capability,
                },
            )
        logger.info("Session grant active for %s — auto-approving obsidian write", session_id)

    # --- Execute the AI's decided mode -----------------------------------
    mode = decision.mode

    # -- DIRECT -----------------------------------------------------------
    if mode == DecisionMode.DIRECT:
        answer = decision.direct_answer or await _generate_direct_answer(ctx, channel)
        return ExecutionResult(
            success=True,
            output=answer,
            mode_used=DecisionMode.DIRECT,
        )

    # -- MEMORY -----------------------------------------------------------
    if mode == DecisionMode.MEMORY:
        if ctx.memory:
            answer = decision.direct_answer or await _generate_memory_answer(ctx, channel)
            return ExecutionResult(
                success=True,
                output=answer,
                mode_used=DecisionMode.MEMORY,
            )
        return ExecutionResult(
            success=False,
            output="No relevant memory found for this request.",
            mode_used=DecisionMode.MEMORY,
        )

    # -- TOOL -------------------------------------------------------------
    if mode == DecisionMode.TOOL:
        capability = decision.preferred_capability

        if not capability:
            # AI chose TOOL mode but did not specify which capability.
            # We do NOT guess. We apply the policy fallback.
            fb = PolicyFallbacks.on_unresolved_tool
            logger.info(
                "AI chose TOOL without specifying capability — "
                "applying fallback '%s' per policy",
                fb.value,
            )
            return await _handle_fallback(
                fb, ctx, decision,
                "AI chose tool mode but did not specify a capability",
                channel,
            )

        tool_result = await execute_tool(
            capability,
            _extract_tool_args(decision, ctx),
        )

        meta: dict[str, Any] = {
            "tool_attempts": tool_result["attempts"],
            "tool_elapsed": tool_result["elapsed"],
        }
        if constraint.approval_required == ApprovalLevel.INFORM:
            meta["user_notice"] = f"Used capability '{capability}' on your behalf"

        if tool_result["success"]:
            raw_output = str(tool_result["result"])
            answer = await _generate_tool_answer(ctx, capability, raw_output, channel)
            return ExecutionResult(
                success=True,
                output=answer,
                mode_used=DecisionMode.TOOL,
                capability_used=capability,
                metadata=meta,
            )
        return ExecutionResult(
            success=False,
            output=f"Tool execution failed: {tool_result['error']}",
            mode_used=DecisionMode.TOOL,
            capability_used=capability,
            metadata=meta,
        )

    # -- AGENT ------------------------------------------------------------
    if mode == DecisionMode.AGENT:
        from agent_loop import run as run_agent_loop
        return await run_agent_loop(ctx, decision, constraint, channel)

    # -- CLARIFY ----------------------------------------------------------
    if mode == DecisionMode.CLARIFY:
        question = decision.clarification_question or "Could you clarify what you need?"
        return ExecutionResult(
            success=True,
            output=question,
            mode_used=DecisionMode.CLARIFY,
        )

    # -- PLAN -------------------------------------------------------------
    if mode == DecisionMode.PLAN:
        from policy_loader import PolicySupervisor

        if PolicySupervisor.enabled:
            return await _handle_supervisor_plan(ctx)
        return await _handle_legacy_plan(ctx)

    # -- EXECUTE ----------------------------------------------------------
    if mode == DecisionMode.EXECUTE:
        plan_id = decision.plan_id

        sv_plan = _try_load_supervisor_plan(plan_id)
        if sv_plan:
            return await _handle_supervisor_execute(sv_plan)

        return await _handle_legacy_execute(plan_id)

    # -- Unknown (should never happen) ------------------------------------
    return ExecutionResult(
        success=False,
        output=f"Unknown execution mode: {mode}",
        mode_used=mode,
    )


# ---------------------------------------------------------------------------
# Supervisor plan handler (Phase 5)
# ---------------------------------------------------------------------------

async def _handle_supervisor_plan(ctx: FormulaContext) -> ExecutionResult:
    """Decompose task via supervisor planner, return plan for approval."""
    try:
        from supervisor.planner import decompose
        from supervisor.store import save_plan as sv_save

        plan = await decompose(
            goal=ctx.task,
            why=ctx.why,
            done=ctx.goal,
            memory_context=ctx.memory or "",
            project_dir=ctx.project_dir,
            tracker=ctx.token_tracker,
            recent_turns=ctx.recent_turns,
        )
        sv_save(plan)

        subtask_lines = []
        for st in plan.subtasks:
            deps = f" (after {', '.join(st.depends_on)})" if st.depends_on else ""
            subtask_lines.append(
                f"| {st.id} | {st.description} | `{st.worker}` | {st.done_criteria}{deps} |"
            )

        project_md_note = ""
        if plan.project_dir:
            project_md_note = (
                f"\n**Project dir:** `{plan.project_dir}`\n"
                f"A `project.md` will be created and updated as work progresses.\n"
            )

        output = (
            f"## Execution Plan\n\n"
            f"**Goal:** {plan.goal}\n"
            f"**Done:** {plan.done}\n"
            + project_md_note + "\n"
            f"| Step | Description | Worker | Done Criteria |\n"
            f"|------|-------------|--------|---------------|\n"
            + "\n".join(subtask_lines) + "\n\n"
            "---\n"
            f"**Plan ID:** `{plan.plan_id}`\n\n"
            "*This plan has not been executed yet.*\n"
            "*Say 'approve' or 'execute plan' to start autonomous execution.*\n"
            "*Or provide feedback to refine the plan.*"
        )

        return ExecutionResult(
            success=True,
            output=output,
            mode_used=DecisionMode.PLAN,
            metadata={
                "plan_generated": True,
                "plan_id": plan.plan_id,
                "supervisor": True,
                "subtask_count": len(plan.subtasks),
                "project_dir": plan.project_dir,
            },
        )
    except Exception:
        logger.exception("Supervisor plan generation failed")
        return ExecutionResult(
            success=False,
            output="Failed to generate an execution plan. Please try again.",
            mode_used=DecisionMode.PLAN,
            metadata={"plan_generated": False, "supervisor": True},
        )


async def _handle_legacy_plan(ctx: FormulaContext) -> ExecutionResult:
    """Original code-change plan path (when supervisor is disabled)."""
    from code_modification import generate_change_plan
    from code_execution import save_plan

    plan_result = await generate_change_plan(
        task=ctx.task,
        memory_context=ctx.memory or "",
    )
    if plan_result["success"]:
        plan_text = plan_result["plan"]
        plan_id = save_plan(
            task=ctx.task,
            plan_text=plan_text,
            files_read=plan_result.get("files_read", []),
            implementation_points=plan_result.get("implementation_points", ""),
        )
        output = (
            "## Change Plan\n\n"
            f"{plan_text}\n\n"
            "---\n"
            f"**Plan ID:** `{plan_id}`\n\n"
            "*This is a plan only — no code has been modified.*\n"
            "*Say 'approve' or 'execute plan' to apply these changes.*\n"
            "*Or provide feedback to refine the plan.*"
        )
        return ExecutionResult(
            success=True,
            output=output,
            mode_used=DecisionMode.PLAN,
            metadata={
                "plan_generated": True,
                "plan_id": plan_id,
                "files_read": plan_result.get("files_read", []),
            },
        )
    return ExecutionResult(
        success=False,
        output=f"Could not generate a change plan: {plan_result.get('error', 'unknown error')}",
        mode_used=DecisionMode.PLAN,
        metadata={"plan_generated": False},
    )


# ---------------------------------------------------------------------------
# Supervisor execute handler (Phase 5)
# ---------------------------------------------------------------------------

def _try_load_supervisor_plan(plan_id: str | None) -> object | None:
    """Try to load a supervisor plan. Returns None if not found or not a supervisor plan."""
    from supervisor.store import load_plan as sv_load, list_plans as sv_list

    if plan_id:
        return sv_load(plan_id)

    active = sv_list(status="approved") or sv_list(status="draft")
    if active:
        return sv_load(active[0]["plan_id"])
    return None


async def _handle_supervisor_execute(plan) -> ExecutionResult:
    """Execute a supervisor plan through the autonomous loop.

    This is called when the decision layer picked EXECUTE mode, meaning
    the user explicitly approved or requested execution. Draft plans are
    approved and run — the require_approval gate lives in _handle_supervisor_plan
    (which shows the plan for review instead of auto-executing).
    """
    from schemas import ExecutionPlan
    from supervisor.loop import run_plan
    from supervisor.store import save_plan as sv_save

    if plan.status == "draft":
        plan.status = "approved"
        sv_save(plan)
        logger.info("Plan %s approved via EXECUTE mode — starting execution", plan.plan_id)

    if plan.status in ("completed", "failed", "cancelled"):
        return ExecutionResult(
            success=plan.status == "completed",
            output=f"Plan `{plan.plan_id}` already finished (status: {plan.status}).",
            mode_used=DecisionMode.EXECUTE,
            metadata={"plan_id": plan.plan_id, "supervisor": True},
        )

    trace = await run_plan(plan)

    step_summary = []
    for st in trace.plan.subtasks:
        icon = {"passed": "✅", "failed": "❌", "skipped": "⏭️", "pending": "⬜"}.get(st.status, "⬜")
        preview = st.result[:100] if st.result else st.error[:100] if st.error else ""
        step_summary.append(f"| {icon} {st.id} | {st.description} | `{st.worker}` | {st.status} | {preview} |")

    output = (
        f"## Plan `{trace.plan.plan_id}` — {trace.plan.status.upper()}\n\n"
        f"**Goal:** {trace.plan.goal}\n"
        f"**Done:** {trace.plan.done}\n\n"
        f"| Step | Description | Worker | Status | Result |\n"
        f"|------|-------------|--------|--------|--------|\n"
        + "\n".join(step_summary) + "\n\n"
        f"**Iterations:** {trace.plan.total_iterations} | "
        f"**Time:** {trace.timing_ms.get('total', 0):.0f}ms"
    )

    return ExecutionResult(
        success=trace.plan.status == "completed",
        output=output,
        mode_used=DecisionMode.EXECUTE,
        metadata={
            "plan_id": trace.plan.plan_id,
            "supervisor": True,
            "status": trace.plan.status,
            "step_logs": trace.step_logs,
            "timing_ms": trace.timing_ms,
        },
    )


async def _handle_legacy_execute(plan_id: str | None) -> ExecutionResult:
    """Original code-execution plan path."""
    from code_execution import (
        approve_plan,
        execute_plan,
        find_latest_plan,
        load_plan,
    )

    if not plan_id:
        latest = find_latest_plan()
        if latest:
            plan_id = latest["plan_id"]
        else:
            return ExecutionResult(
                success=False,
                output="No plan_id specified and no pending plans found.",
                mode_used=DecisionMode.EXECUTE,
            )

    plan = load_plan(plan_id)
    if not plan:
        return ExecutionResult(
            success=False,
            output=f"Plan '{plan_id}' not found.",
            mode_used=DecisionMode.EXECUTE,
        )

    if plan["status"] == "pending":
        approval = await approve_plan(plan_id)
        if not approval["success"]:
            return ExecutionResult(
                success=False,
                output=f"Approval failed: {approval.get('error')}",
                mode_used=DecisionMode.EXECUTE,
                metadata={"plan_id": plan_id},
            )
        diff_preview = approval.get("diff", "")
        output = (
            f"## Plan `{plan_id}` approved. Diff generated:\n\n"
            f"```diff\n{diff_preview[:3000]}\n```\n\n"
            "---\n"
            "*Say 'apply' or 'execute' to write these changes to disk.*"
        )
        return ExecutionResult(
            success=True,
            output=output,
            mode_used=DecisionMode.EXECUTE,
            metadata={"plan_id": plan_id, "phase": "approved"},
        )

    if plan["status"] == "approved":
        exec_result = await execute_plan(plan_id)
        if exec_result["success"]:
            modified = exec_result.get("files_modified", [])
            output = (
                f"## Plan `{plan_id}` executed successfully.\n\n"
                f"**Files modified ({len(modified)}):**\n"
                + "\n".join(f"- {f}" for f in modified)
            )
        else:
            modified = exec_result.get("files_modified", [])
            failed = exec_result.get("files_failed", [])
            output = (
                f"## Plan `{plan_id}` partially executed.\n\n"
                f"**Succeeded ({len(modified)}):**\n"
                + "\n".join(f"- {f}" for f in modified)
                + f"\n\n**Failed ({len(failed)}):**\n"
                + "\n".join(f"- {f}" for f in failed)
            )
            for entry in exec_result.get("log", []):
                if not entry.get("success"):
                    output += f"\n  Error: {entry.get('error', 'unknown')}"

        return ExecutionResult(
            success=exec_result["success"],
            output=output,
            mode_used=DecisionMode.EXECUTE,
            metadata={
                "plan_id": plan_id,
                "phase": "executed",
                "log": exec_result.get("log", []),
            },
        )

    if plan["status"] in ("executed", "partial"):
        return ExecutionResult(
            success=True,
            output=f"Plan `{plan_id}` has already been executed (status: {plan['status']}).",
            mode_used=DecisionMode.EXECUTE,
            metadata={"plan_id": plan_id},
        )

    return ExecutionResult(
        success=False,
        output=f"Plan `{plan_id}` has unexpected status: {plan['status']}",
        mode_used=DecisionMode.EXECUTE,
        metadata={"plan_id": plan_id},
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve_fallback_for(blocked_mode: DecisionMode) -> DecisionMode:
    """Pick the correct policy fallback based on which mode was blocked."""
    if blocked_mode == DecisionMode.TOOL:
        return PolicyFallbacks.on_unavailable_capability
    return PolicyFallbacks.on_blocked_mode


def _extract_tool_args(decision: DecisionResult, ctx: FormulaContext) -> dict[str, Any]:
    """Build tool arguments from the decision and context.

    Prefers AI-extracted tool_args from the Decision layer (semantic extraction).
    Falls back to cleaning the user text and mapping it into the tool's declared
    primary_arg.  The cleaning step strips common imperative verbs so "read brain.py"
    becomes "brain.py" instead of passing raw user text as a file path.
    """
    if decision.tool_args is not None:
        return decision.tool_args

    logger.warning(
        "Decision layer did not provide tool_args for %s — using cleaned fallback",
        decision.preferred_capability,
    )

    capability = decision.preferred_capability or ""
    param_name = resolve_primary_arg(capability)
    cleaned = _clean_primary_value(ctx.task, param_name)
    return {param_name: cleaned}


_IMPERATIVE_PREFIXES = (
    "read ", "open ", "show ", "get ", "fetch ", "display ", "print ",
    "cat ", "view ", "load ", "check ", "list ", "find ", "search ",
    "write ", "create ", "delete ", "remove ", "run ", "execute ",
)


def _clean_primary_value(raw: str, param_name: str) -> str:
    """Best-effort extraction of the tool's primary value from raw user text.

    For path-like params: strips leading verbs and trailing conversational noise.
    For query-like params: returns as-is (user text IS the query).
    """
    if param_name in ("query", "task", "content", "filter", "item"):
        return raw

    text = raw.strip()
    lower = text.lower()
    for prefix in _IMPERATIVE_PREFIXES:
        if lower.startswith(prefix):
            text = text[len(prefix):].strip()
            break

    trailing = text.rsplit(" ", 1)
    if len(trailing) == 2 and trailing[1].lower() in (
        "file", "please", "now", "thanks", "for", "me",
    ):
        text = trailing[0].strip()

    return text
