# schemas.py — Data Contracts

File: `backend/schemas.py`

---

### DecisionMode (enum)

- VALUES: direct, tool, memory, clarify, plan
- ROLE: closed vocabulary for what the AI can decide; used across all layers

---

### ApprovalLevel (enum)

- VALUES: none, inform, ask
- ROLE: how much user involvement constraint requires

---

### TaskRequest (model)

- FIELDS: user_input, session_id, metadata (dict with optional why/goal)
- ROLE: raw input that enters the pipeline

---

### FormulaContext (model)

- FIELDS: memory (M), task (T), why (W), goal (G)
- ROLE: the four semantic inputs to Decision(M, T, W, G)

---

### DecisionResult (model)

- FIELDS: mode, needs_external_data, intent_summary, reason, preferred_capability (optional), confidence, direct_answer (optional), clarification_question (optional)
- ROLE: output of Decision layer — what the AI wants to do
- NOTE: preferred_capability is explicitly optional; null is valid even in TOOL mode

---

### ConstraintResult (model)

- FIELDS: allowed, allowed_capabilities, approval_required, reason, original_mode, original_intent, unresolved, low_confidence_flag, feasibility
- ROLE: output of Constraint layer — what is permitted
- NOTE: no final_mode, no fallback_mode — constraint never rewrites the decision
- `original_mode`: the AI's decision mode, preserved exactly as received
- `original_intent`: the AI's intent summary, preserved exactly as received
- `unresolved`: true when the decision cannot cleanly proceed but constraint is not silently fixing it
- `low_confidence_flag`: true when the AI's confidence is below the system threshold
- `feasibility`: when a preferred capability is unavailable, classifies it as "buildable", "external_system", or "unrealistic"; null otherwise; signal only, never enforcement

---

### ExecutionResult (model)

- FIELDS: success, output, mode_used, capability_used (optional), metadata
- ROLE: output of Execute layer — what actually happened

---

### PipelineTrace (model)

- FIELDS: request, context, decision, constraint, execution
- ROLE: full inspectable record of one pipeline run
