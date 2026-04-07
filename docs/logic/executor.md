# executor.py — Action Layer

File: `backend/executor.py`

---

### execute(ctx, decision, constraint)

- IN: FormulaContext + DecisionResult + ConstraintResult
- DOES: reads decision.mode directly (never a rewritten mode from constraint), then:
  - if constraint blocked → applies policy fallback via _handle_fallback
  - if approval required → pauses, asks user
  - DIRECT → returns AI's direct_answer or generates one via LLM
  - MEMORY → returns memory context or reports none found
  - TOOL with capability → runs the tool, returns result
  - TOOL without capability → does NOT guess; applies policy `on_unresolved_tool` fallback
  - CLARIFY → returns AI's clarification question
  - PLAN → v1 placeholder, reports not yet implemented
- OUT: ExecutionResult (success, output, mode_used, capability_used, metadata)
- ROLE: Execute — determines what actually happens
- FAIL: tool failures reported in result; LLM failures return error message; always produces an ExecutionResult

---

### _handle_fallback(fallback, ctx, decision, block_reason)

- IN: fallback mode from policy, context, original decision, reason for block
- DOES: executes the policy-defined fallback — direct (generate answer), clarify (ask user), or fail (report block)
- OUT: ExecutionResult with metadata recording fallback was applied
- ROLE: Execute (fallback path)
- FAIL: LLM failure in direct fallback → returns error string

---

### _resolve_fallback_for(blocked_mode)

- IN: the mode that was blocked
- DOES: maps blocked mode to correct policy fallback key — tool blocks use `on_unavailable_capability`, all others use `on_blocked_mode`
- OUT: fallback DecisionMode from policy.json
- ROLE: Execute (fallback routing)
- FAIL: cannot fail — reads from already-loaded policy

---

### _extract_tool_args(decision, ctx)

- IN: decision and context
- DOES: looks up the tool's declared primary_arg name (not keyword-matched), maps user task text to that parameter
- OUT: dict of tool arguments
- ROLE: Execute (tool argument preparation)
- FAIL: unknown capability → uses "input" as parameter name
