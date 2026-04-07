# User Identity
- Name: Arnis / Arnis Plume
- Personal context:
  - in Canada
  - originally from Latvia
  - role/style: system architect, builder, learner

# Project: AP
- Project/system/repo name: `AP`
- AP is an experimental AI operating core / AI-first decision backend.
- Core mission: semantic understanding should drive action, not keyword matching or brittle heuristics.
- Backend direction: Python + FastAPI.
- User wants the system optimized for one user while keeping the foundation scalable.
- Possible later phase: vector database / vector-based semantic memory search.

## Core Architecture
- Locked architecture:
  - `Decision → Constraint → Execute`
- Locked decisions:
  - Decision layer uses LLM semantic evaluation, not keyword lists.
  - Constraint layer never re-decides; it only shapes and limits.
  - Executor only performs what has been approved.
- Established explanation:
  - think first, limit second, act last
  - Decision = semantic judgment / intent understanding
  - Constraint = rules, permissions, capability limits
  - Execute = action only; “hands, not the mind”

## Core Formula
- Canonical formula:
  - `Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )`
- Meaning established:
  - `M = Memory`
  - `T = Task`
  - `W = Why`
  - `G = Goal`
  - `R = Rules`
  - `P = Permissions`
  - `A = Available capabilities`
- Important principle:
  - execution should be “dumb in a good way”: no reinterpretation, no guessing, no changing intent

## Answer / Data Flow
- Architectural sequence established:
  1. receive user message as task/context
  2. retrieve relevant memory
  3. Decision layer selects what is needed
  4. Constraint layer checks rules / permissions / capabilities
  5. Executor generates answer or performs action
  6. memory system selectively stores meaningful signal afterward
- Practical routing examples discussed:
  - direct
  - tool
  - memory
  - clarify
  - plan
  - execute
- Clean ASCII flow established conceptually:
  - `User Message → Understand Task → Retrieve Memory → Decision → Constrain → Execute → Return Response → Remember`

# User Preferences / Working Style
- Prefers clean, modular architecture over quick hacks.
- Values explainability / inspectable decisions.
- Wants semantic, inspectable routing rather than heuristic keyword behavior.
- When discussing “source code,” first distinguish between:
  - internal model/system prompt access
  - local AP app/backend source files on the user’s machine
- User sometimes asks for very simple, short explanations after deeper architectural discussion.

# Verified File Access / Code References

## `AP1.py`
- `AP1.py` in Documents was successfully read.
- Verified content:
  ```python
  print("Hello World")
  ```
- Established meaning:
  - `.py` is a Python script/source file.
  - Running this file prints `Hello World` to the console.

## `executor.py`
- `executor.py` was partially shown/read.
- Verified visible details:
  - It is the Execution Layer.
  - Described role:
    - `Execute(DecisionResult, ConstraintResult, FormulaContext) -> ExecutionResult`
    - reads `decision.mode` and `constraint`
    - if allowed, executes; if blocked, applies policy fallback
    - does not reinterpret user intent
    - never guesses a capability the AI did not choose
    - fallback behavior defined in `policy.json`
  - Visible imports/references:
    - `openai.AsyncOpenAI`
    - `config.settings`
    - `policy_loader` with `PolicyFallbacks`, `PolicyLLM`, `PolicyPrompts`
    - `schemas` with `ApprovalLevel`, `ConstraintResult`, `DecisionMode`, `DecisionResult`, `ExecutionResult`, `FormulaContext`
    - `tool_executor.execute_tool`
    - `tool_router.resolve_primary_arg`
  - Visible implementation detail:
    - `_build_llm_client()` builds an `AsyncOpenAI` client using `settings.openai_api_key` and optional `PolicyLLM.llm_base_url`
    - `_generate_direct_answer(ctx: FormulaContext)` starts with `PolicyPrompts.executor_system`
    - if `ctx.memory` exists, it appends:
      - `{"role": "system", "content": f"Available context:\n{ctx.memory}"}`

# Observed Failure Modes / Diagnostics
- Confirmed issue: ambiguous follow-up `"nice what is that"` was misrouted to memory/context instead of being grounded in the immediately preceding tool result from `AP1.py`.
- Diagnosis:
  - context-selection / routing failure
  - likely pronoun resolution failure for `"that"`
  - memory/context was injected or prioritized too aggressively over recent tool output
- Correct behavior for similar cases:
  - if a recent tool result exists and user asks `"what is that"` / similar follow-up, resolve reference to the latest result first before falling back to long-term memory
- Important distinction established:
  - the memory dump response did **not** come from `AP1.py`
  - it came from stored memory/context

# Source-Code Access Clarification
- If user asks whether the system can “see its source code,” first clarify whether they mean:
  - internal model/system prompt
  - local AP app/backend source files
- Established truthful constraint:
  - do not claim access to files like `retriever.py`, `brain.py`, or `schemas.py` unless their contents or paths are actually provided/read.

# Unresolved / Open Loops
- Files mentioned but not yet actually read/verified:
  - `retriever.py`
  - `brain.py`
  - `schemas.py`
- If user wants analysis of those files, next step is to provide file paths or contents for inspection.