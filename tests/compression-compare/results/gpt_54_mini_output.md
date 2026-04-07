# User Identity
- Name: Arnis / Arnis Plume
- Location: Canada; originally from Latvia
- Role/style: system architect, builder, learner

# Project: AP
- Repo/system name: `AP`
- Experimental AI operating core / AI-first decision backend
- Mission: semantic understanding should drive action, not keyword matching or brittle heuristics
- Backend direction: Python + FastAPI
- Optimized for one user first, but foundation should remain scalable
- Possible later phase: vector database / vector-based semantic memory search

# Core Architecture
- Locked architecture: `Decision → Constraint → Execute`
- Decision layer:
  - uses LLM semantic evaluation, not keyword lists
  - determines intent / what should be done
- Constraint layer:
  - never re-decides
  - only shapes, limits, checks rules / permissions / capabilities
- Executor:
  - only performs approved actions
  - should be “dumb in a good way”: no reinterpretation, no guessing, no changing intent
- Mental model:
  - think first, limit second, act last
  - Decision = semantic judgment / intent understanding
  - Constraint = rules, permissions, capability limits
  - Execute = action only; “hands, not the mind”

# Canonical Formula / Flow
- Formula:
  - `Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )`
- Meanings:
  - `M = Memory`
  - `T = Task`
  - `W = Why`
  - `G = Goal`
  - `R = Rules`
  - `P = Permissions`
  - `A = Available capabilities`
- Established flow:
  - `User Message → Understand Task → Retrieve Memory → Decision → Constrain → Execute → Return Response → Remember`
- Practical routing modes discussed:
  - direct
  - tool
  - memory
  - clarify
  - plan
  - execute

# User Preferences / Working Style
- Prefers clean, modular architecture over quick hacks
- Values explainability / inspectable decisions
- Wants semantic, inspectable routing rather than heuristic keyword behavior
- When discussing “source code,” first distinguish between:
  - internal model/system prompt access
  - local AP app/backend source files on the user’s machine
- Sometimes wants very simple, short explanations after deeper architectural discussion

# Verified File Access / Code References

## `AP1.py`
- Successfully read from Documents
- Verified content:
  ```python
  print("Hello World")
  ```
- Meaning:
  - `.py` is a Python script/source file
  - running it prints `Hello World` to the console

## `executor.py`
- Partially read / shown
- Verified role:
  - Execution Layer
  - `Execute(DecisionResult, ConstraintResult, FormulaContext) -> ExecutionResult`
  - reads `decision.mode` and `constraint`
  - if allowed, executes
  - if blocked, applies policy fallback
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
  - if `ctx.memory` exists, it is added as extra system context

# Observed Behavior / Debugging Notes
- A prior misrouting occurred where a follow-up like “nice what is that” was answered from memory/context instead of the recent file result
- Diagnosis established:
  - this was a routing/context-selection failure, not a filesystem issue
  - likely the system resolved “that” to stored memory instead of the last tool result (`print("Hello World")`)
- Important lesson:
  - recent tool results should be preferred when a follow-up refers to “that” / “it” / similar ambiguous references, unless stronger evidence points elsewhere

# Recent Interaction Patterns
- Simple greetings like “Hi” were answered with “Hi Arnis.”
- Simple arithmetic requests were answered directly
- User has asked to inspect local files and explain what they do
- User has asked whether the assistant can see its own source code; response clarified the distinction between internal model/system prompt vs local AP codebase

# Open / Unresolved
- `retriever.py`, `brain.py`, and `schemas.py` were mentioned, but their actual contents were not available in the captured context
- No confirmed details yet for those files
