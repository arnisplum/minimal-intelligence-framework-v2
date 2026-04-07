"""
Agent Loop — iterative ReAct reasoning with OpenAI native tool calling.

    think → act → observe → repeat

The loop runs within a single user turn.  The LLM decides which tools to
call, the loop executes them, feeds results back, and repeats until the
LLM produces a final text answer or a guard limit is reached.

Every individual tool call is checked against the constraint layer.
Streaming progress is emitted through PipelineChannel.
"""

from __future__ import annotations

import json
import logging
import time
from typing import TYPE_CHECKING, Any

from constraint import constrain
from llm_client import effective_executor_model, effective_extra_body, get_client
from project_capabilities import capability_registry_for_project
from policy_loader import PolicyAgentLoop, PolicyLLM, PolicyPrompts
from schemas import (
    ConstraintResult,
    DecisionMode,
    DecisionResult,
    ExecutionResult,
    FormulaContext,
)
from tool_executor import execute_tool
from tool_router import openai_tool_schemas

if TYPE_CHECKING:
    from pipeline_channel import PipelineChannel

logger = logging.getLogger(__name__)

# Keep full text for the most recent N tool messages; shorten older ones for synthesis context.
_AGENT_TOOL_COMPRESS_KEEP = 8

# Mid-loop: keep this many recent tool results at full fidelity during the active loop.
_MID_LOOP_KEEP_RECENT = 4
_MID_LOOP_SUMMARY_CHARS = 300

_SYNTHESIS_SYSTEM = (
    "You have reached the iteration or tool-call limit, or the run stopped early. "
    "Produce your best answer now using the information gathered so far. "
    "Do not call any more tools. Output plain text or markdown only."
)


def _compress_mid_loop(
    messages: list[dict[str, Any]],
    keep_recent: int = _MID_LOOP_KEEP_RECENT,
) -> None:
    """Compress older tool results **in-place** to keep context lean during the loop.

    Keeps the most recent *keep_recent* tool messages at full fidelity.
    Older tool messages whose content exceeds a threshold are truncated to
    a short preview so that subsequent LLM calls see less noise.
    """
    tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    if len(tool_indices) <= keep_recent:
        return
    for idx in tool_indices[:-keep_recent]:
        content = messages[idx].get("content", "")
        if len(content) > _MID_LOOP_SUMMARY_CHARS * 2:
            messages[idx]["content"] = (
                content[:_MID_LOOP_SUMMARY_CHARS]
                + f"\n... [compressed mid-loop, was {len(content)} chars]"
            )


def _compress_tool_history(
    messages: list[dict[str, Any]],
    keep_recent_tools: int = _AGENT_TOOL_COMPRESS_KEEP,
) -> list[dict[str, Any]]:
    tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    if len(tool_indices) <= keep_recent_tools:
        return list(messages)
    drop = set(tool_indices[:-keep_recent_tools])
    out: list[dict[str, Any]] = []
    for i, m in enumerate(messages):
        if i in drop:
            c = m.get("content", "")
            out.append({
                **m,
                "content": f"[Earlier tool output omitted ({len(str(c))} chars)]",
            })
        else:
            out.append(dict(m))
    return out


async def _synthesize_final_answer(
    client: Any,
    model_id: str,
    messages: list[dict[str, Any]],
    *,
    channel: PipelineChannel | None,
    tracker: Any,
    use_stream: bool,
    extra_body: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """One or two LLM calls without tools. Returns (text, debug metadata)."""
    syn_msgs: list[dict[str, Any]] = list(messages)
    syn_msgs.append({"role": "system", "content": _SYNTHESIS_SYSTEM})
    last_finish: str | None = None
    for attempt in (1, 2):
        text = ""
        if use_stream and channel:
            syn_kwargs: dict[str, Any] = {
                "model": model_id,
                "temperature": PolicyLLM.executor_temperature,
                "messages": syn_msgs,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            if extra_body:
                syn_kwargs["extra_body"] = extra_body
            stream = await client.chat.completions.create(**syn_kwargs)
            stream_usage = None
            async for chunk in stream:
                if channel.is_cancelled:
                    break
                ch0 = chunk.choices[0] if chunk.choices else None
                if ch0:
                    reasoning = getattr(ch0.delta, "reasoning_content", None) or ""
                    delta = ch0.delta.content or ""
                    if reasoning:
                        await channel.emit("reasoning", {"text": reasoning})
                    if delta:
                        text += delta
                        await channel.emit("token", {"text": delta})
                    fr = getattr(ch0, "finish_reason", None)
                    if fr:
                        last_finish = fr
                if hasattr(chunk, "usage") and chunk.usage is not None:
                    stream_usage = chunk.usage
            if tracker and stream_usage:
                tracker.record(
                    stream_usage, model=model_id, label=f"agent_synthesis_s{attempt}_stream",
                )
        else:
            nsyn_kwargs: dict[str, Any] = {
                "model": model_id,
                "temperature": PolicyLLM.executor_temperature,
                "messages": syn_msgs,
            }
            if extra_body:
                nsyn_kwargs["extra_body"] = extra_body
            resp = await client.chat.completions.create(**nsyn_kwargs)
            ch0 = resp.choices[0]
            last_finish = getattr(ch0, "finish_reason", None)
            msg = ch0.message
            text = (msg.content or "").strip()
            if getattr(msg, "refusal", None):
                logger.warning("Agent synthesis refusal (attempt %s): %s", attempt, msg.refusal)
            if tracker and resp.usage:
                tracker.record(resp.usage, model=model_id, label=f"agent_synthesis_s{attempt}")
        text = text.strip()
        if text:
            return text, {
                "synthesis_finish_reason": last_finish,
                "synthesis_attempts": attempt,
            }
        logger.warning(
            "Agent loop synthesis empty (attempt %d/2) finish_reason=%s msg_count=%d",
            attempt, last_finish, len(syn_msgs),
        )
        syn_msgs.append({
            "role": "user",
            "content": (
                "Your reply had no visible text. Write the final answer now: "
                "at least two sentences, plain text or markdown, based on the tool results above."
            ),
        })
    return "", {
        "synthesis_finish_reason": last_finish,
        "synthesis_attempts": 2,
    }


def _build_initial_messages(
    ctx: FormulaContext,
) -> list[dict[str, Any]]:
    """Build the starting message array for the agent loop LLM calls."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": PolicyPrompts.identity},
        {"role": "system", "content": PolicyPrompts.rules},
        {"role": "system", "content": PolicyPrompts.agent_loop_ops},
    ]

    if ctx.memory:
        messages.append({"role": "system", "content": f"Available context:\n{ctx.memory}"})

    for turn in ctx.recent_turns:
        user_text = turn.get("user_input", "")
        ai_text = turn.get("ai_output", turn.get("output_preview", ""))
        if user_text:
            messages.append({"role": "user", "content": user_text})
        if ai_text:
            messages.append({"role": "assistant", "content": ai_text})

    messages.append({"role": "user", "content": ctx.task})
    return messages


def effective_agent_tool_capabilities(agent_mode: bool, project: str) -> list[str]:
    """Policy-enabled + registered capabilities, minus project denylist and write tools when agent off."""
    from memory.storage.tool_scope import load_disabled_capabilities
    from rules import default_capabilities, default_permissions
    from tool_router import available_capabilities

    disabled = load_disabled_capabilities(project)
    write_blocked = default_permissions.agent_mode_required
    out: list[str] = []
    for cap in available_capabilities():
        if not default_capabilities.is_available(cap):
            continue
        if cap in disabled:
            continue
        if not agent_mode and cap in write_blocked:
            continue
        out.append(cap)
    return out


async def run(
    ctx: FormulaContext,
    decision: DecisionResult,
    constraint_result: ConstraintResult,
    channel: PipelineChannel | None = None,
) -> ExecutionResult:
    """Execute the ReAct agent loop.

    Returns an ExecutionResult with the synthesised final answer, or a
    partial result if a guard limit was reached.
    """
    client = get_client()
    model_id = effective_executor_model()
    extra = effective_extra_body()
    messages = _build_initial_messages(ctx)
    caps_list = effective_agent_tool_capabilities(ctx.agent_mode, ctx.project)
    tools = openai_tool_schemas(filter_capabilities=caps_list)

    if not tools:
        return ExecutionResult(
            success=False,
            output="No tools are available for the agent loop.",
            mode_used=DecisionMode.AGENT,
            metadata={"agent_loop": True, "reason": "no_tools"},
        )

    max_iter = PolicyAgentLoop.max_iterations
    max_calls = PolicyAgentLoop.max_tool_calls
    timeout = PolicyAgentLoop.timeout_seconds

    total_tool_calls = 0
    t_start = time.perf_counter()
    iteration = 0
    stop_reason: str | None = None

    from policy_loader import PolicyCostTracking
    token_budget = PolicyCostTracking.max_tokens_per_request

    for iteration in range(1, max_iter + 1):
        # --- Guard: cancellation ---
        if channel and channel.is_cancelled:
            logger.info("Agent loop cancelled at iteration %d", iteration)
            stop_reason = "cancelled"
            break

        # --- Guard: timeout ---
        elapsed = time.perf_counter() - t_start
        if elapsed > timeout:
            logger.info("Agent loop timeout (%.1fs) at iteration %d", elapsed, iteration)
            stop_reason = "timeout"
            break

        # --- Guard: token budget ---
        if ctx.token_tracker and ctx.token_tracker.total_tokens > token_budget:
            logger.info("Agent loop token budget exceeded (%d > %d) at iteration %d",
                        ctx.token_tracker.total_tokens, token_budget, iteration)
            stop_reason = "token_budget"
            break

        # --- LLM call with tool definitions ---
        try:
            llm_kwargs: dict[str, Any] = {
                "model": model_id,
                "temperature": PolicyLLM.executor_temperature,
                "messages": messages,
                "tools": tools,
                "tool_choice": "auto",
            }
            if extra:
                llm_kwargs["extra_body"] = extra
            response = await client.chat.completions.create(**llm_kwargs)
        except Exception:
            logger.exception("Agent loop LLM call failed at iteration %d", iteration)
            return ExecutionResult(
                success=False,
                output="Agent loop encountered an LLM error.",
                mode_used=DecisionMode.AGENT,
                metadata={"agent_loop": True, "iterations": iteration},
            )

        tracker = ctx.token_tracker
        if tracker and response.usage:
            tracker.record(response.usage, model=model_id, label=f"agent_iter_{iteration}")

        choice = response.choices[0]
        assistant_msg = choice.message

        # --- Final answer (no tool calls) ---
        if not assistant_msg.tool_calls:
            final_text = assistant_msg.content or ""
            reasoning = getattr(assistant_msg, "reasoning_content", None) or ""

            if channel and reasoning:
                await channel.emit("reasoning", {"text": reasoning})
            if channel and final_text:
                await channel.emit("token", {"text": final_text})

            return ExecutionResult(
                success=True,
                output=final_text or "Agent loop completed but produced no text.",
                mode_used=DecisionMode.AGENT,
                metadata={
                    "agent_loop": True,
                    "iterations": iteration,
                    "total_tool_calls": total_tool_calls,
                    "elapsed_seconds": round(time.perf_counter() - t_start, 1),
                    "stop_reason": "answered_in_loop",
                    "finish_reason": getattr(choice, "finish_reason", None),
                },
            )

        # --- Process tool calls ---
        messages.append(assistant_msg.model_dump(exclude_none=True))

        for tc in assistant_msg.tool_calls:
            capability = tc.function.name
            try:
                args = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                args = {}

            # Emit tool_call event
            if channel:
                await channel.emit("agent_step", {
                    "iteration": iteration,
                    "action": "tool_call",
                    "tool": capability,
                    "args": args,
                })

            # Per-tool constraint check
            tool_decision = DecisionResult(
                mode=DecisionMode.TOOL,
                needs_external_data=True,
                intent_summary=f"Agent loop tool call: {capability}",
                reason="Agent loop iteration",
                preferred_capability=capability,
                confidence=decision.confidence,
                tool_args=args,
            )
            tool_constraint = constrain(
                tool_decision,
                agent_mode=ctx.agent_mode,
                user_input=ctx.task,
                capabilities=capability_registry_for_project(ctx.project),
            )

            if not tool_constraint.allowed:
                logger.info("Agent loop: tool '%s' blocked — %s", capability, tool_constraint.reason)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": f"BLOCKED: {tool_constraint.reason}",
                })
                if channel:
                    await channel.emit("agent_step", {
                        "iteration": iteration,
                        "action": "blocked",
                        "tool": capability,
                        "preview": tool_constraint.reason,
                    })
                continue

            # Execute the tool
            total_tool_calls += 1
            tool_result = await execute_tool(capability, args)

            result_text = ""
            if tool_result["success"]:
                raw = tool_result["result"]
                result_text = str(raw) if raw is not None else ""
                if len(result_text) > 8000:
                    result_text = result_text[:8000] + "\n... (truncated)"
            else:
                result_text = f"ERROR: {tool_result['error']}"

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result_text,
            })

            if channel:
                preview = result_text[:200] if len(result_text) > 200 else result_text
                await channel.emit("agent_step", {
                    "iteration": iteration,
                    "action": "tool_result",
                    "tool": capability,
                    "success": tool_result["success"],
                    "preview": preview,
                })

            # Guard: max tool calls
            if total_tool_calls >= max_calls:
                logger.info("Agent loop reached max tool calls (%d)", max_calls)
                stop_reason = "max_tool_calls"
                break

        # Compress older tool results to keep context lean for the next iteration
        _compress_mid_loop(messages)

        # Break outer loop too if tool call limit hit
        if total_tool_calls >= max_calls:
            break

    if stop_reason is None:
        stop_reason = "max_iterations"

    # --- Guards exhausted: synthesize a partial answer ---
    elapsed = round(time.perf_counter() - t_start, 1)
    logger.info(
        "Agent loop ended — stop_reason=%s iterations=%d tool_calls=%d elapsed=%.1fs",
        stop_reason, iteration, total_tool_calls, elapsed,
    )

    compressed = _compress_tool_history(messages)
    tracker = ctx.token_tracker
    synth_meta: dict[str, Any] = {}
    try:
        final_text, synth_meta = await _synthesize_final_answer(
            client,
            model_id,
            compressed,
            channel=channel,
            tracker=tracker,
            use_stream=bool(channel),
            extra_body=extra,
        )
    except Exception:
        logger.exception("Agent loop final synthesis failed")
        final_text = ""
        synth_meta = {"synthesis_error": True}

    fallback_no_answer = "Agent loop completed but could not produce a final answer."
    fallback_synth_error = (
        "Agent loop gathered data but failed to synthesize an answer."
    )
    if synth_meta.get("synthesis_error"):
        out = fallback_synth_error
        ok = False
    elif final_text:
        out = final_text
        ok = True
    else:
        out = fallback_no_answer
        ok = False

    return ExecutionResult(
        success=ok,
        output=out,
        mode_used=DecisionMode.AGENT,
        metadata={
            "agent_loop": True,
            "iterations": iteration,
            "total_tool_calls": total_tool_calls,
            "elapsed_seconds": elapsed,
            "guard_triggered": True,
            "stop_reason": stop_reason,
            **synth_meta,
        },
    )
