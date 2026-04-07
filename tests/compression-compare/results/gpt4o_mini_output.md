## User Identity
- **Name**: Arnis / Arnis Plume
- **Personal context**:
  - Location: Canada
  - Originally from Latvia
  - Role/style: system architect, builder, learner

## Project: AP
- **Project/system/repo name**: `AP`
- **Description**: Experimental AI operating core / AI-first decision backend.
- **Core mission**: Semantic understanding should drive action, not keyword matching or brittle heuristics.
- **Backend direction**: Python + FastAPI.
- **User optimization goal**: System optimized for one user while keeping the foundation scalable.
- **Possible later phase**: Vector database / vector-based semantic memory search.

## Core Architecture
- **Locked architecture**:
  - `Decision → Constraint → Execute`
- **Locked decisions**:
  - Decision layer uses LLM semantic evaluation, not keyword lists.
  - Constraint layer never re-decides; it only shapes and limits.
  - Executor only performs what has been approved.
- **Established explanation**:
  - Think first, limit second, act last.
  - Decision = semantic judgment / intent understanding.
  - Constraint = rules, permissions, capability limits.
  - Execute = action only; “hands, not the mind.”

## Core Formula
- **Canonical formula**:
  - `Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )`
- **Meaning established**:
  - `M = Memory`
  - `T = Task`
  - `W = Why`
  - `G = Goal`
  - `R = Rules`
  - `P = Permissions`
  - `A = Available capabilities`
- **Important principle**: Execution should be “dumb in a good way”: no reinterpretation, no guessing, no changing intent.

## Answer / Data Flow
- **Architectural sequence established**:
  1. Receive user message as task/context.
  2. Retrieve relevant memory.
  3. Decision layer selects what is needed.
  4. Constraint layer checks rules / permissions / capabilities.
  5. Executor generates answer or performs action.
  6. Memory system selectively stores meaningful signal afterward.
- **Practical routing examples discussed**:
  - Direct
  - Tool
  - Memory
  - Clarify
  - Plan
  - Execute
- **Clean ASCII flow established conceptually**:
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
- **Location**: Documents
- **Content**:
  ```python
  print("Hello World")
  ```
- **Meaning**: 
  - `.py` is a Python script/source file.
  - Running this file prints `Hello World` to the console.

### `executor.py`
- **Role**: Execution Layer.
- **Function**:
  - `Execute(DecisionResult, ConstraintResult, FormulaContext) -> ExecutionResult`
  - Reads `decision.mode` and `constraint`.
  - Executes if allowed; applies policy fallback if blocked.
  - Does not reinterpret user intent; never guesses a capability the AI did not choose.
  - Fallback behavior defined in `policy.json`.
- **Visible imports/references**:
  - `openai.AsyncOpenAI`
  - `config.settings`
  - `policy_loader` with `PolicyFallbacks`, `PolicyLLM`, `PolicyPrompts`
  - `schemas` with `ApprovalLevel`, `ConstraintResult`, `DecisionMode`, `DecisionResult`, `ExecutionResult`, `FormulaContext`
  - `tool_executor.execute_tool`
  - `tool_router.resolve_primary_arg`
- **Implementation detail**:
  - `_build_llm_client()` builds an `AsyncOpenAI` client using `settings.openai_api_key` and optional `PolicyLLM.llm_base_url`.

## Recent Conversations / Context
- **User interactions**:
  - User requested to check the file `AP1.py` in the Documents folder.
  - User inquired about the content of `AP1.py` and its function.
  - User expressed confusion regarding the system's response to a follow-up question, which returned a memory dump instead of the expected file content.
  - User asked about the contents of `executor.py` and requested to see its code.
  - User expressed interest in understanding the functions of other files (`retriever.py`, `brain.py`, `schemas.py`) but was informed that the system needed the actual files to provide accurate information.

## Unresolved Issues / Open Loops
- User has not yet provided the contents or paths for `retriever.py`, `brain.py`, or `schemas.py` for further inspection.
- Clarification needed on the context routing failure that led to the incorrect response regarding the file content.