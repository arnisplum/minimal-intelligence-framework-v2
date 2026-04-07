"""
Decision Layer — the AI brain.

    Decision(M, T, W, G)  →  DecisionResult

This layer determines what is *actually needed* by semantically evaluating the
full request context.  It is NOT a keyword detector.  The primary intelligence
comes from an LLM evaluating memory, task, purpose, and goal together.

Routing is expressed via **native tool calling** — the LLM picks one of seven
route_* functions whose schemas are defined in decision_tools.py.  This works
reliably with both GPT-5.4 and Qwen 3.6 Plus.

All behavioral defaults (temperature, model, system prompt, fallback mode)
are loaded from policy.json / prompts/ — nothing is silently hardcoded here.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from config import settings
from decision_tools import TOOL_NAME_TO_MODE, decision_tool_schemas
from llm_client import effective_decision_model, get_client
from policy_loader import PolicyFallbacks, PolicyLLM, PolicyPrompts
from schemas import DecisionMode, DecisionResult, FormulaContext

logger = logging.getLogger(__name__)


def _build_user_message(ctx: FormulaContext) -> str:
    """Format formula inputs into a clear prompt for the LLM.

    Static memory (profile, project, compressed history) goes here.
    Recent conversation is injected as real user/assistant turns
    by _build_decision_messages() — NOT included in this string.
    """
    parts = [f"T (task): {ctx.task}"]
    if ctx.memory:
        parts.insert(0, f"M (memory): {ctx.memory}")
    if ctx.why:
        parts.append(f"W (why): {ctx.why}")
    if ctx.goal:
        parts.append(f"G (goal): {ctx.goal}")
    if ctx.agent_mode:
        parts.append(
            "Agent Mode: ENABLED — you may use tool, plan, and execute modes; "
            "filesystem/git writes are allowed per constraint."
        )
    else:
        parts.append(
            "Agent Mode: DISABLED — plan and execute modes are blocked; "
            "filesystem.* and git write tools are blocked. "
            "**Obsidian vault (obsidian.*): still use route_tool** with the right capability "
            "(add_task, list_add, etc.) — writes run immediately (inform_after), not Agent Mode. "
            "Do not refuse Obsidian writes by asking to enable Agent Mode. "
            "Use route_direct only when no tool is needed (no live web, no files, no vault). "
            "For time-sensitive or location-specific facts (weather, news, prices), use "
            "route_tool + web.search even with Agent Mode off. "
            "After you proposed a default (e.g. city) and the user confirms (ok / yes / do that), "
            "call route_tool + web.search — do not answer from memory alone."
        )
    return "\n".join(parts)


def _build_decision_messages(ctx: FormulaContext) -> list[dict[str, str]]:
    """Build the full message array for the decision LLM call.

    Pipe-separated system messages for clarity and prefix caching:
        [system] Identity (stable, cached across decision + executor)
        [system] Rules (stable, cached)
        [system] Decision operations (layer-specific instructions)
        [user/assistant] Recent conversation turns
        [user] Formula context (M, T, W, G)
    """
    messages: list[dict[str, str]] = [
        {"role": "system", "content": PolicyPrompts.identity},
        {"role": "system", "content": PolicyPrompts.rules},
        {"role": "system", "content": PolicyPrompts.decision_ops},
    ]

    for turn in ctx.recent_turns:
        user_text = turn.get("user_input", "")
        ai_text = turn.get("ai_output", turn.get("output_preview", ""))
        if user_text:
            messages.append({"role": "user", "content": user_text})
        if ai_text:
            messages.append({"role": "assistant", "content": ai_text})

    messages.append({"role": "user", "content": _build_user_message(ctx)})
    return messages


def _coerce_mode(value: str) -> DecisionMode:
    """Convert an LLM-returned mode string to a DecisionMode enum.
    On unknown values, falls back to the mode defined in
    policy.json → fallback_behavior.on_unknown_mode_value."""
    try:
        return DecisionMode(value)
    except ValueError:
        logger.warning(
            "Unknown mode value '%s' from LLM — falling back to policy default '%s'",
            value,
            PolicyFallbacks.on_unknown_mode_value.value,
        )
        return PolicyFallbacks.on_unknown_mode_value


def _parse_tool_call_result(message: Any) -> DecisionResult | None:
    """Extract a DecisionResult from the LLM's native tool call response.

    Returns None if the message has no tool calls (fallback path).
    """
    if not getattr(message, "tool_calls", None):
        return None

    tc = message.tool_calls[0]
    tool_name = tc.function.name
    mode_str = TOOL_NAME_TO_MODE.get(tool_name)
    if mode_str is None:
        logger.warning("Unknown routing tool '%s' — ignoring", tool_name)
        return None

    try:
        args = json.loads(tc.function.arguments)
    except json.JSONDecodeError:
        logger.warning("Failed to parse tool call arguments for %s", tool_name)
        args = {}

    mode = _coerce_mode(mode_str)

    needs_external = mode in (DecisionMode.TOOL, DecisionMode.AGENT)

    return DecisionResult(
        mode=mode,
        needs_external_data=needs_external,
        intent_summary=args.get("intent_summary", ""),
        reason=args.get("reason", "LLM did not provide a reason"),
        preferred_capability=args.get("preferred_capability"),
        confidence=float(args.get("confidence", 0.5)),
        direct_answer=args.get("direct_answer"),
        clarification_question=args.get("clarification_question"),
        tool_args=args.get("tool_args"),
        plan_id=args.get("plan_id") or None,
    )


def _parse_content_fallback(raw: str, task: str) -> DecisionResult:
    """Fallback: extract routing intent from message content.

    Handles two patterns:
    1. Thinking-model ``<tool_call>`` syntax emitted as text
    2. Legacy JSON blob from providers without tool_choice support
    """
    text = raw.strip()

    # Pattern 1: thinking-model <tool_call> syntax (e.g. Qwen with thinking)
    cap_match = re.search(r"<function=(\w+\.\w+)>", text)
    if cap_match:
        capability = cap_match.group(1)
        tool_args: dict[str, Any] | None = None
        # Try to extract parameters from <parameter=key>value</parameter>
        param_matches = re.findall(
            r"<parameter=(\w+)>\s*(.*?)\s*</parameter>", text, re.DOTALL,
        )
        if param_matches:
            tool_args = {k: v.strip() for k, v in param_matches}
        logger.info(
            "Content fallback: extracted <tool_call> syntax — capability=%s",
            capability,
        )
        return DecisionResult(
            mode=DecisionMode.TOOL,
            needs_external_data=True,
            intent_summary=task,
            reason="Extracted from model tool-call text output",
            preferred_capability=capability,
            confidence=0.7,
            tool_args=tool_args,
        )

    # Pattern 2: JSON blob
    if text.startswith("```"):
        lines = text.splitlines()
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        if start == -1:
            return DecisionResult(
                mode=PolicyFallbacks.on_decision_error,
                needs_external_data=False,
                intent_summary=task,
                reason="Could not parse decision layer response",
                confidence=0.0,
            )
        decoder = json.JSONDecoder()
        data, _ = decoder.raw_decode(text, start)

    return DecisionResult(
        mode=_coerce_mode(data.get("mode", "direct")),
        needs_external_data=bool(data.get("needs_external_data", False)),
        intent_summary=data.get("intent_summary", task),
        reason=data.get("reason", "LLM did not provide a reason"),
        preferred_capability=data.get("preferred_capability"),
        confidence=float(data.get("confidence", 0.5)),
        direct_answer=data.get("direct_answer"),
        clarification_question=data.get("clarification_question"),
        tool_args=data.get("tool_args"),
        plan_id=data.get("plan_id"),
    )


async def decide(ctx: FormulaContext) -> DecisionResult:
    """
    Semantic AI evaluation of the full request.

    Calls the LLM with (M, T, W, G) using native tool calling and returns
    a structured DecisionResult.  On LLM failure, falls back to the mode
    defined in policy.json → fallback_behavior.on_decision_error.
    """
    client = get_client()

    try:
        model_id = effective_decision_model()
        tools = decision_tool_schemas()

        kwargs: dict[str, Any] = {
            "model": model_id,
            "temperature": PolicyLLM.decision_temperature,
            "messages": _build_decision_messages(ctx),
            "tools": tools,
            "tool_choice": "auto",
            "extra_body": {"enable_thinking": False},
        }

        response = await client.chat.completions.create(**kwargs)

        if ctx.token_tracker and response.usage:
            ctx.token_tracker.record(response.usage, model=model_id, label="decision")

        message = response.choices[0].message

        # Primary path: native tool call
        result = _parse_tool_call_result(message)

        # Retry once: model returned content instead of calling a route_* tool.
        if result is None:
            logger.info("Decision: model returned content instead of tool call — retrying with nudge")
            retry_messages = list(kwargs["messages"])
            retry_messages.append({"role": "assistant", "content": message.content or ""})
            retry_messages.append({
                "role": "user",
                "content": "Please call one of the route_* functions to make your routing decision.",
            })
            kwargs["messages"] = retry_messages
            response2 = await client.chat.completions.create(**kwargs)

            if ctx.token_tracker and response2.usage:
                ctx.token_tracker.record(response2.usage, model=model_id, label="decision_retry")

            result = _parse_tool_call_result(response2.choices[0].message)

        # Final fallback: parse content as JSON or extract <tool_call> syntax
        if result is None:
            raw = message.content or "{}"
            logger.info("Decision: no tool call after retry — using content fallback")
            result = _parse_content_fallback(raw, ctx.task)

        logger.info(
            "Decision: mode=%s confidence=%.2f summary=%s",
            result.mode.value,
            result.confidence,
            result.intent_summary,
        )
        return result

    except Exception:
        fallback_mode = PolicyFallbacks.on_decision_error
        logger.exception(
            "Decision layer LLM call failed — falling back to policy default '%s'",
            fallback_mode.value,
        )
        return DecisionResult(
            mode=fallback_mode,
            needs_external_data=False,
            intent_summary=ctx.task,
            reason=(
                f"Decision layer encountered an error; "
                f"falling back to '{fallback_mode.value}' per policy"
            ),
            confidence=0.0,
            direct_answer=None,
        )
