# AP Phase 8 — Agent Loop & Long-Running Sessions

> Status: NOT STARTED
> Created: 2026-04-04
> Goal: Make AP capable of sustained autonomous work — multi-tool reasoning, conversation continuity, and resilience over long sessions

---

## Problem Statement

AP's current architecture is **single-shot**: one user message → one decision → one tool call → one response. For complex tasks ("research X and write a summary", "debug this error", "build this feature"), the user must manually drive every step. The supervisor handles multi-step plans, but those are pre-decomposed and rigid — they can't adapt based on what the AI discovers mid-execution.

This phase closes the gap between "chatbot that can use one tool" and "agent that can reason, act, and iterate autonomously."

---

## Current Architecture (What Exists)

| Component | What It Does | Limitation |
|-----------|-------------|------------|
| **Single-turn pipeline** (`brain.py`) | decide → constrain → execute → verify → remember | One tool call per user message. No chaining. |
| **Supervisor loop** (`supervisor/loop.py`) | Executes pre-planned subtasks with retries and parallelism | Fixed plan — can't adapt based on intermediate results. |
| **Verification** (`verifier.py`) | Quality gate with retry/escalate | Only checks final output, not intermediate steps. |
| **SSE streaming** (`process_stream`) | Stage events to frontend | No token streaming, no heartbeat, no reconnection. |
| **Memory** (`memory/`) | Retrieves relevant context per request | No explicit conversation window — depends on compression quality. |

---

## Phase 8A — ReAct Agent Loop (The Core)

### What

An iterative reasoning loop within a single user turn: **think → act → observe → repeat** until the AI decides it has enough information to answer.

### Why

Without this, every complex question requires the user to relay information step by step:
- "Search for X" → user gets result → "Now summarize it" → user gets summary
- Should be: user asks "Research X and summarize" → AI searches → observes → decides to search more or synthesize → responds

### Design

```
User message
    ↓
Decision layer → mode = TOOL (or AGENT)
    ↓
┌─────────────────────────────────┐
│  Agent Loop (max N iterations)  │
│                                 │
│  1. LLM decides next action     │
│     - tool_call → execute tool  │
│     - final_answer → exit loop  │
│  2. Tool result → append to     │
│     conversation context        │
│  3. Yield SSE progress event    │
│  4. Back to step 1              │
│                                 │
│  Guards:                        │
│  - max_iterations from policy   │
│  - max_tool_calls from policy   │
│  - total token budget           │
│  - timeout                      │
└─────────────────────────────────┘
    ↓
Verification → memory → response
```

### Implementation

- New file: `backend/agent_loop.py`
- New `DecisionMode`: `AGENT` (or extend `TOOL` mode with iteration support)
- Decision layer classifies: does this need a single tool call or iterative reasoning?
- Executor delegates to `agent_loop.run()` when mode is AGENT
- Uses OpenAI function calling / tool use API natively (the AI decides which tools and when)
- Each iteration emits SSE events so the frontend can show live progress

### Policy Controls (`policy.json`)

```json
"agent_loop": {
    "enabled": true,
    "max_iterations": 10,
    "max_tool_calls": 8,
    "timeout_seconds": 120,
    "allowed_tools": ["web.search", "filesystem.read", "code.analyze", "browser.navigate"],
    "require_agent_mode_for_write_tools": true
}
```

### Constraints

- Agent loop respects the same constraint layer as single-turn — every tool call goes through `constrain()`
- Write tools (filesystem.write, terminal) still require Agent Mode
- The loop NEVER runs unbounded — policy limits are hard caps
- Each tool call is logged in the trace for full inspectability

---

## Phase 8B — Conversation Context Window

### What

Pass recent conversation history into each pipeline call so the AI remembers what was just discussed.

### Why

Currently each `brain.process()` receives only `user_input` as a string. The AI has no reliable short-term memory — it depends on the memory engine's retrieval, which is designed for long-term context, not "what did you say 2 messages ago."

### Design

- `TaskRequest` gains an optional `conversation_history: list[dict]` field
- Frontend sends last N messages (configurable, default 10) with each request
- `brain.py` injects history into `FormulaContext` before `decide()`
- Decision and executor prompts include the conversation window
- History is **in addition to** memory retrieval, not a replacement

### Fallback

If frontend doesn't send history (API clients, older frontend), the pipeline works exactly as today — no breaking change.

---

## Phase 8C — Token Streaming

### What

Stream LLM response tokens to the frontend in real time instead of waiting for the full response.

### Why

Long direct answers (5-15 seconds) show nothing until complete. This feels broken. Users expect to see text appear as it's generated.

### Design

- Executor's `_generate_direct_answer()` and `_generate_tool_answer()` use the OpenAI streaming API
- `process_stream` yields `token` SSE events as chunks arrive
- Frontend renders tokens incrementally (like ChatGPT)
- Final `output` event still fires with the complete text for trace assembly

### SSE Events (New)

```
event: token
data: {"text": "The "}

event: token
data: {"text": "answer "}

event: token
data: {"text": "is..."}

event: output
data: {"text": "The answer is..."}   ← full text for trace
```

---

## Phase 8D — Resilience & Connection Handling

### What

Make long sessions survive network issues, server restarts, and slow operations.

### Sub-Features

#### 8D.1 — SSE Reconnection
- Frontend detects connection drop and auto-reconnects
- Backend assigns a `request_id` to each pipeline run
- On reconnect, frontend can poll `/process/{request_id}/status` for result
- Supervisor SSE already has keepalive — extend to main pipeline

#### 8D.2 — Cancellation Propagation
- Frontend `abort()` signal reaches the backend
- Backend cancels in-flight LLM calls (`httpx` cancellation)
- Supervisor loop checks cancellation flag between steps
- Terminal worker kills subprocess on cancel

#### 8D.3 — Pipeline Heartbeat
- During long operations (LLM calls, tool execution), emit periodic keepalive SSE events
- Prevents proxy/browser timeout on idle connections
- Every 5 seconds: `event: heartbeat\ndata: {"elapsed_ms": 5000}\n\n`

#### 8D.4 — Memory Backpressure
- Replace fire-and-forget `asyncio.create_task` with a bounded task pool
- Max 3 concurrent background memory tasks
- If pool is full, queue with backpressure (or drop oldest non-critical task)
- Log when tasks are deferred or dropped

---

## Phase 8E — Adaptive Re-planning (Supervisor Enhancement)

### What

When a supervisor step fails or returns unexpected results, re-plan remaining steps instead of cascading failure.

### Why

Current behavior: step fails → retry N times → mark failed → skip all downstream → plan fails. This is correct but fragile — one bad step kills the whole plan even when the goal is still achievable via a different approach.

### Design

- After step failure (all retries exhausted), before marking plan failed:
  1. Collect: original goal, completed step results, failed step error
  2. Call planner with "replanning" context: "Steps 1-3 done, step 4 failed because X, re-plan steps 5-7"
  3. Replace remaining subtasks with new plan
  4. Continue loop with updated plan
- Policy controls:
  - `max_replans`: 2 (prevent infinite replanning)
  - `replan_on_failure`: true/false

### Constraint

- Re-planning uses the same planner and policy limits as initial planning
- Each replan is logged in `SupervisorTrace` with before/after comparison
- Re-planning does NOT retry the failed step with different args — it generates entirely new steps

---

## Phase 8F — Observability & Cost Tracking

### What

Track token usage, API costs, and timing across long sessions.

### Why

Long agent loops burn tokens fast. Without visibility, costs spiral and there's no way to optimize.

### Design

- Capture `usage` (prompt_tokens, completion_tokens) from every OpenAI API call
- Add `token_usage` and `estimated_cost` to `PipelineTrace`
- Supervisor trace tracks cumulative tokens across all subtasks
- Agent loop tracks tokens per iteration
- Frontend displays cost in PipelinePanel (per-message and session total)

### Policy Control

```json
"cost_limits": {
    "max_tokens_per_request": 50000,
    "max_tokens_per_session": 500000,
    "warn_at_percentage": 80
}
```

---

## Implementation Order

| Phase | Depends On | Effort | Impact |
|-------|-----------|--------|--------|
| **8B — Conversation Context** | Nothing | Small | High — immediate quality improvement |
| **8C — Token Streaming** | Nothing | Medium | High — perceived responsiveness |
| **8D — Resilience** | Nothing | Medium | High — stops crashes and hangs |
| **8A — ReAct Agent Loop** | 8B, 8C | Large | Critical — the whole point |
| **8E — Adaptive Re-planning** | 8A working | Medium | Medium — supervisor reliability |
| **8F — Cost Tracking** | 8A working | Small | Medium — operational visibility |

Recommended order: **8B → 8C → 8D → 8A → 8E → 8F**

Start with the foundations (context, streaming, resilience) before building the agent loop on top.

---

## Testing Strategy

### Stability Tests (Long-Running)

1. **Rapid-fire 20+ messages** — test memory backpressure and context continuity
2. **Agent loop with 8+ tool calls** — test iteration limits and token budget
3. **Supervisor plan with 10+ steps** — test re-planning and timing
4. **Kill backend mid-plan** — test plan resumption from disk
5. **Drop network mid-SSE** — test frontend reconnection
6. **Mixed modes in one session** — direct, tool, agent, plan — test state isolation

### Correctness Tests

7. **Agent loop respects constraints** — blocked tools are never called
8. **Context window accuracy** — AI correctly references message N-5
9. **Cost limits enforced** — loop stops at token budget
10. **Cancellation works** — abort kills in-flight work within 2 seconds

---

## Out of Scope (This Phase)

- Multi-agent collaboration (two AIs working together)
- Persistent background agents (run while user is away)
- Voice/audio input
- Image generation tools
- Plugin system for third-party tools

---

## Files That Will Be Created or Modified

### New Files
- `backend/agent_loop.py` — ReAct loop implementation
- `tests/test_agent_loop.py` — Agent loop unit tests

### Modified Files
- `backend/schemas.py` — New `AGENT` mode, conversation history field, token tracking
- `backend/brain.py` — Conversation context injection, heartbeat, backpressure
- `backend/executor.py` — Delegate to agent loop, token streaming
- `backend/policy.json` — Agent loop and cost limit settings
- `backend/verifier.py` — Step-level verification option
- `backend/supervisor/loop.py` — Re-planning support, cancellation
- `frontend/src/hooks/useChat.ts` — Send conversation history, handle tokens
- `frontend/src/lib/api.ts` — Reconnection, new event types
- `frontend/src/components/Chat.tsx` — Token-by-token rendering
- `frontend/src/components/ActivityLog.tsx` — Agent loop step display
