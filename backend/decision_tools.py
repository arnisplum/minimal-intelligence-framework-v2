"""
Decision Tools — native function-calling schemas for the decision layer.

Instead of asking the LLM to output a custom JSON structure, we present
routing decisions as tool calls.  The LLM picks one of seven route_*
functions, and the decision layer maps the call to a DecisionResult.

Benefits:
    - Reliable with Qwen 3.6 Plus (optimised for native tool calling)
    - Works with GPT-5.4 and any OpenAI-compatible model
    - Schema-validated structured output — no JSON fence stripping
"""

from __future__ import annotations

from typing import Any

from policy_loader import PolicyCapabilities


def _enabled_capability_names() -> list[str]:
    return sorted(k for k, v in PolicyCapabilities.all_entries().items() if v)


def decision_tool_schemas() -> list[dict[str, Any]]:
    """Build the OpenAI-format tools list for the decision routing call.

    The capability enum in route_tool is generated from enabled
    capabilities in policy.json so it stays in sync automatically.
    """
    caps = _enabled_capability_names()

    return [
        {
            "type": "function",
            "function": {
                "name": "route_direct",
                "description": (
                    "Answer from internal reasoning alone. No tools or external data needed. "
                    "Use when the task is answerable from your knowledge, the provided memory "
                    "context, or recent conversation history."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "intent_summary": {
                            "type": "string",
                            "description": "One sentence: what the user actually needs",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Why a direct answer is appropriate",
                        },
                        "confidence": {
                            "type": "number",
                            "description": "0.0–1.0 confidence in this routing decision",
                        },
                        "direct_answer": {
                            "type": "string",
                            "description": "The complete answer to the user's question",
                        },
                    },
                    "required": ["intent_summary", "reason", "confidence", "direct_answer"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "route_tool",
                "description": (
                    "Use ONE specific tool capability for an external action or data lookup. "
                    "Choose this when exactly one tool call is enough to satisfy the request."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "intent_summary": {
                            "type": "string",
                            "description": "One sentence: what the user actually needs",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Why this tool/capability is needed",
                        },
                        "confidence": {
                            "type": "number",
                            "description": "0.0–1.0 confidence",
                        },
                        "preferred_capability": {
                            "type": "string",
                            "enum": caps,
                            "description": "The capability to invoke",
                        },
                        "tool_args": {
                            "type": "object",
                            "description": (
                                "REQUIRED structured arguments for the chosen tool. "
                                "Extract the actual values from the user message — "
                                "never pass raw user text. Key names must match the "
                                "tool's parameter names. Examples: "
                                "web.search → {\"query\": \"latest news on AI\"}, "
                                "code.read → {\"path\": \"brain.py\"}, "
                                "filesystem.read → {\"path\": \"/home/user/file.txt\"}, "
                                "obsidian.add_task → {\"task\": \"Buy groceries\", \"date\": \"2026-04-05\"}"
                            ),
                        },
                    },
                    "required": [
                        "intent_summary",
                        "reason",
                        "confidence",
                        "preferred_capability",
                        "tool_args",
                    ],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "route_agent",
                "description": (
                    "Iterative multi-tool reasoning. Use when the task needs 2+ tool calls "
                    "to research, compare, or analyze before answering. The agent loop "
                    "picks tools dynamically — do NOT specify a capability here."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "intent_summary": {
                            "type": "string",
                            "description": "One sentence: what the user actually needs",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Why multi-step tool reasoning is needed",
                        },
                        "confidence": {
                            "type": "number",
                            "description": "0.0–1.0 confidence",
                        },
                    },
                    "required": ["intent_summary", "reason", "confidence"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "route_memory",
                "description": (
                    "Answer using the provided memory context. Use when the answer already "
                    "exists in the memory (M) section. Also produce a direct_answer."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "intent_summary": {
                            "type": "string",
                            "description": "One sentence: what the user actually needs",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Why memory contains the answer",
                        },
                        "confidence": {
                            "type": "number",
                            "description": "0.0–1.0 confidence",
                        },
                        "direct_answer": {
                            "type": "string",
                            "description": "The answer derived from memory context",
                        },
                    },
                    "required": ["intent_summary", "reason", "confidence", "direct_answer"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "route_clarify",
                "description": (
                    "Ask the user for clarification. ONLY when the request is genuinely "
                    "ambiguous on first encounter. Never clarify after user confirms "
                    "(yes/do it/proceed). Never clarify when the answer is in conversation."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "intent_summary": {
                            "type": "string",
                            "description": "One sentence: what seems ambiguous",
                        },
                        "reason": {
                            "type": "string",
                            "description": "What specifically is unclear",
                        },
                        "confidence": {
                            "type": "number",
                            "description": "0.0–1.0 confidence",
                        },
                        "clarification_question": {
                            "type": "string",
                            "description": "ONE clear question to resolve the ambiguity",
                        },
                    },
                    "required": [
                        "intent_summary",
                        "reason",
                        "confidence",
                        "clarification_question",
                    ],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "route_plan",
                "description": (
                    "Multi-step task requiring autonomous execution plan. Use for tasks with "
                    "3+ sequential operations that modify state (create files, run commands, "
                    "build projects, code changes, refactoring)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "intent_summary": {
                            "type": "string",
                            "description": "One sentence: what the user wants built/changed",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Why this needs a multi-step plan",
                        },
                        "confidence": {
                            "type": "number",
                            "description": "0.0–1.0 confidence",
                        },
                    },
                    "required": ["intent_summary", "reason", "confidence"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "route_execute",
                "description": (
                    "Execute or approve an existing plan. Trigger words: approve, execute, "
                    "do it, go ahead, proceed, apply, confirm."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "intent_summary": {
                            "type": "string",
                            "description": "One sentence: what the user wants executed",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Why execution mode is appropriate",
                        },
                        "confidence": {
                            "type": "number",
                            "description": "0.0–1.0 confidence",
                        },
                        "plan_id": {
                            "type": "string",
                            "description": (
                                "The plan_id to execute, if mentioned by the user. "
                                "Leave empty if user just says 'approve' or 'do it'."
                            ),
                        },
                    },
                    "required": ["intent_summary", "reason", "confidence"],
                },
            },
        },
    ]


TOOL_NAME_TO_MODE: dict[str, str] = {
    "route_direct": "direct",
    "route_tool": "tool",
    "route_agent": "agent",
    "route_memory": "memory",
    "route_clarify": "clarify",
    "route_plan": "plan",
    "route_execute": "execute",
}
