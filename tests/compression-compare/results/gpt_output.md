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

# Observed Failure Mode / Diagnostic
- Confirmed issue: a follow-up question like “nice what is that” was misrouted.
- What happened:
  - instead of resolving “that” to the immediately previous tool result from `AP1.py` (`print("Hello World")`),
  - the system answered from stored memory/context and dumped memory-like content.
- Diagnosis:
  - routing/context-selection failure
  - likely reference resolution failure for ambiguous follow-up
  - possible over-aggressive memory injection into answer path
- Important distinction:
  - the incorrect response did **not** come from `AP1.py`
  - it came from memory/context provided to the system
- Desired behavior for similar cases:
  - prefer the most recent relevant tool result for pronouns like “that”
  - only use memory as support, not as the primary answer source, when a fresh tool result is the obvious referent

# Access / Capability Clarification
- When user asked “can you see your sorce code”, the correct clarification was established:
  - ask whether they mean:
    - internal model/system prompt
    - local AP app/backend source files on their machine
- If they mean local AP codebase, request file or folder path before claiming access.

# Unresolved / Open Loops
- User asked about:
  - `retriever.py`
  - `brain.py`
  - line count of `schemas.py`
- These were **not** actually available/read in the provided context.
- Status:
  - unresolved pending actual file contents or file paths.
- Future handling:
  - do not infer contents of `retriever.py`, `brain.py`, or `schemas.py` without reading them first.