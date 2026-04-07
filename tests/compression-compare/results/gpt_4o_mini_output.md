## User Identity
- **Name:** Arnis / Arnis Plume
- **Personal context:**
  - Location: Canada
  - Originally from Latvia
  - Role/Style: System architect, builder, learner

## Project: AP
- **Project/System/Repo Name:** `AP`
- **Description:** Experimental AI operating core / AI-first decision backend.
- **Core Mission:** Semantic understanding should drive action, not keyword matching or brittle heuristics.
- **Backend Direction:** Python + FastAPI.
- **User Optimization Goal:** System optimized for one user while keeping the foundation scalable.
- **Possible Future Phase:** Vector database / vector-based semantic memory search.

## Core Architecture
- **Locked Architecture:**
  - `Decision → Constraint → Execute`
- **Locked Decisions:**
  - Decision layer uses LLM semantic evaluation, not keyword lists.
  - Constraint layer never re-decides; it only shapes and limits.
  - Executor only performs what has been approved.
- **Established Explanation:**
  - Think first, limit second, act last.
  - **Decision:** Semantic judgment / intent understanding.
  - **Constraint:** Rules, permissions, capability limits.
  - **Execute:** Action only; “hands, not the mind.”

## Core Formula
- **Canonical Formula:**
  - `Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )`
- **Meaning Established:**
  - `M = Memory`
  - `T = Task`
  - `W = Why`
  - `G = Goal`
  - `R = Rules`
  - `P = Permissions`
  - `A = Available capabilities`
- **Important Principle:** Execution should be “dumb in a good way”: no reinterpretation, no guessing, no changing intent.

## Answer / Data Flow
- **Architectural Sequence Established:**
  1. Receive user message as task/context.
  2. Retrieve relevant memory.
  3. Decision layer selects what is needed.
  4. Constraint layer checks rules / permissions / capabilities.
  5. Executor generates answer or performs action.
  6. Memory system selectively stores meaningful signal afterward.
- **Practical Routing Examples Discussed:**
  - Direct
  - Tool
  - Memory
  - Clarify
  - Plan
  - Execute
- **Clean ASCII Flow Established Conceptually:**
  - `User Message → Understand Task → Retrieve Memory → Decision → Constrain → Execute → Return Response → Remember`

## User Preferences / Working Style
- Prefers clean, modular architecture over quick hacks.
- Values explainability / inspectable decisions.
- Wants semantic, inspectable routing rather than heuristic keyword behavior.
- When discussing “source code,” first distinguish between:
  - Internal model/system prompt access.
  - Local AP app/backend source files on the user’s machine.
- User sometimes asks for very simple, short explanations after deeper architectural discussion.

## Verified File Access / Code References

### `AP1.py`
- **Location:** Documents
- **Content:**
  ```python
  print("Hello World")
  ```
- **Meaning Established:** 
  - `.py` is a Python script/source file.
  - Running this file prints `Hello World` to the console.

### `executor.py`
- **Description:** Execution Layer.
- **Role:**
  - `Execute(DecisionResult, ConstraintResult, FormulaContext) -> ExecutionResult`
  - Reads `decision.mode` and `constraint`.
  - If allowed, executes; if blocked, applies policy fallback.
  - Does not reinterpret user intent.
  - Never guesses a capability the AI did not choose.
  - Fallback behavior defined in `policy.json`.
- **Visible Imports/References:**
  - `openai.AsyncOpenAI`
  - `config.settings`
  - `policy_loader` with `PolicyFallbacks`, `PolicyLLM`, `PolicyPrompts`
  - `schemas` with `ApprovalLevel`, `ConstraintResult`, `DecisionMode`, `DecisionResult`, `ExecutionResult`, `FormulaContext`
  - `tool_executor.execute_tool`
  - `tool_router.resolve_primary_arg`
- **Implementation Detail:**
  - `_build_llm_client()` builds an `AsyncOpenAI` client using `settings.openai_api_key` and optional `PolicyLLM.llm_base_url`.
  - `_generate_direct_answer(ctx: FormulaContext)` starts with `PolicyPrompts.executor_system`.

## Recent Conversations / Key Events
- **File Inspection Requests:**
  - User requested to check `AP1.py` in the Documents folder.
  - User confirmed understanding of `.py` files and their function.
- **Context Misrouting Issue:**
  - User questioned why the system returned memory content instead of file-related answers.
  - Identified as a context leak / misrouting issue, not a filesystem issue.
- **Source Code Inquiry:**
  - User asked about accessing internal model/system prompt or local AP app/backend source files.
- **Arithmetic Queries:**
  - User requested results for simple arithmetic operations (e.g., `4+5`, `3+3`).
- **File Content Requests:**
  - User requested to see `executor.py` and inquired about other files (`retriever.py`, `brain.py`, `schemas.py`).

## Unresolved Issues / Open Loops
- User has not yet provided contents or paths for `retriever.py`, `brain.py`, or `schemas.py` for further inspection.
- Need to clarify the context routing mechanism to prevent future misinterpretations.