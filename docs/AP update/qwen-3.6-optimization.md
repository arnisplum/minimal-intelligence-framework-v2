# Qwen 3.6 Plus — Optimization Plan for AP

> Status: **Active** — implementation in progress
> Priority order: most impactful changes first

## Problem

When using Qwen 3.6 Plus via the UI model selector, the AI outputs tool calls as raw text
(`<tool_call> {"code.read": "brain.py"} </tool_call>`) instead of executing them.

Root cause: `decision.py` uses `response_format={"type": "json_object"}` with a 362-line system
prompt to route decisions. Qwen 3.6 Plus is optimized for **native tool calling** (the `tools`
parameter), not unstructured JSON generation from long prompts. The agent loop (`agent_loop.py`)
already uses native tool calling and works correctly.

---

## Item 1 — Convert Decision Layer to Native Tool Calling (CRITICAL)

**Problem**: Decision layer uses custom JSON output parsing. Qwen 3.6 returns malformed JSON or
outputs tool-call syntax as text instead of using the API properly.

**Solution**: Replace `response_format={"type": "json_object"}` with OpenAI-native `tools` parameter.
Define seven routing "tools" that the LLM calls to express its routing decision:

| Tool | Mode | When |
|------|------|------|
| `route_direct` | DIRECT | Answerable from reasoning alone |
| `route_tool` | TOOL | ONE external action needed |
| `route_agent` | AGENT | 2+ tool calls needed |
| `route_memory` | MEMORY | Answer in provided context |
| `route_clarify` | CLARIFY | Genuinely ambiguous request |
| `route_plan` | PLAN | Multi-step state-changing task |
| `route_execute` | EXECUTE | Approve/run existing plan |

**Files changed**:
- `backend/decision_tools.py` — NEW: tool schemas for routing
- `backend/decision.py` — use `tools` + `tool_choice="required"` instead of `response_format`
- `backend/prompts/decision_system.md` — shortened from 362→~120 lines (JSON schema docs removed, capability tables compacted)

---

## Item 2 — Add `preserve_thinking` for Qwen 3.6 (HIGH)

**Problem**: Qwen 3.6 Plus supports chain-of-thought reasoning via `enable_thinking` and
`preserve_thinking` parameters. Without them, the model loses reasoning context in multi-turn
agent loops.

**Solution**: Pass `extra_body={"enable_thinking": True, "preserve_thinking": True}` for Qwen
providers. Controlled by a `thinking` boolean in the provider config.

**Files changed**:
- `backend/policy.json` — add `"thinking": true` to qwen36 provider
- `backend/policy_loader.py` — add `thinking` to `LLMProviderRouteSpec`
- `backend/llm_client.py` — add `effective_extra_body()` helper
- `backend/agent_loop.py` — pass `extra_body` to LLM calls
- `backend/executor.py` — pass `extra_body` to LLM calls

---

## Item 3 — Per-Layer Model Routing (HIGH)

**Problem**: `llm_providers` sets one model (`decision_model`) for the entire pipeline. This means
the decision layer (cheap, ~200 tokens) and the executor/agent loop (expensive, 2-10K tokens)
always use the same model. No way to run GPT-5.4 for decisions and Qwen 3.6 for execution.

**Solution**: Add optional `executor_model` and `planner_model` fields to provider configs. When
set, those layers use the specified model. When unset, they fall back to `decision_model`.

**Files changed**:
- `backend/policy.json` — add `executor_model`, `planner_model` to qwen36 provider
- `backend/policy_loader.py` — add fields to `LLMProviderRouteSpec`
- `backend/llm_client.py` — add `effective_executor_model()`, `effective_planner_model()`
- `backend/executor.py` — use `effective_executor_model()`
- `backend/agent_loop.py` — use `effective_executor_model()`
- `backend/supervisor/planner.py` — use `effective_planner_model()`

---

## Item 4 — Shorten Decision Prompt (MEDIUM)

**Result of Item 1.** When capabilities move to tool schemas and JSON output format is replaced by
native tool calling, the decision_system.md prompt shrinks automatically:
- Remove: JSON schema documentation (~40 lines)
- Remove: verbose capability tables with examples (~100 lines)
- Compact: keep capability quick-reference (~20 lines)
- Keep: core philosophy, mode selection guide, anti-patterns, agent mode rules

362 lines → ~120 lines. Fewer tokens per decision call = faster + cheaper.

---

## Item 5 — Stream `reasoning_content` to Frontend (MEDIUM)

**Problem**: When `enable_thinking` is active, Qwen 3.6 returns `reasoning_content` alongside
the main `content`. This reasoning is currently discarded.

**Solution**: Stream `reasoning_content` as a new `reasoning` SSE event. Frontend renders it
in a collapsible small-font section above the main response.

**Backend changes**:
- `backend/executor.py` — capture `delta.reasoning_content` in streaming, emit `reasoning` events
- `backend/agent_loop.py` — same for agent loop streaming

**Frontend changes**:
- `frontend/src/types/api.ts` — add `reasoning` to StreamEvent union, add `reasoning_content` to ChatMessage
- `frontend/src/hooks/useChat.ts` — add `reasoningText` state, handle `reasoning` events
- `frontend/src/App.tsx` — pass `reasoningText` through
- `frontend/src/components/Chat.tsx` — render collapsible reasoning section (small font, minimizable)
- `frontend/src/components/Message.tsx` — show stored reasoning on completed messages

**UI behavior**:
- During streaming: "Thinking..." label with expanding reasoning text in small muted font
- After completion: collapsible "Show reasoning" toggle on the message
- Reasoning section uses 80% text size, muted color, mono font

---

## Item 6 — Update Frontend Model Selector (LOW)

Show per-layer routing info in the model selector dropdown once Item 3 is done.
Currently shows just the provider name; could show "Qwen 3.6 → decision + executor".

---

## Cost Impact

Qwen 3.6 Plus pricing (DashScope international, approximate):
- Input: ~$0.50 / 1M tokens
- Output: ~$2.00 / 1M tokens

vs GPT-5.4:
- Input: $2.00 / 1M tokens
- Output: $8.00 / 1M tokens

**4x cheaper input, 4x cheaper output.** For a typical session with 20 turns:
- GPT-5.4: ~$0.15-0.40
- Qwen 3.6 Plus: ~$0.04-0.10
