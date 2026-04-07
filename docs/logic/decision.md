# decision.py — AI Brain

File: `backend/decision.py`

---

### decide(ctx)

- IN: FormulaContext with Memory, Task, Why, Goal
- DOES: sends (M, T, W, G) to LLM for semantic evaluation; AI determines whether request needs direct answer, tool, memory, clarification, or plan; AI may optionally suggest a capability but is never required to
- OUT: DecisionResult (mode, needs_external_data, intent_summary, reason, preferred_capability, confidence, direct_answer, clarification_question)
- ROLE: Decision(M, T, W, G) — determines what should be done
- FAIL: LLM call fails → returns decision with mode from policy.json `on_decision_error`, confidence 0.0

---

### _coerce_mode(value)

- IN: mode string returned by LLM
- DOES: converts to known DecisionMode; unrecognized values fall back to policy.json `on_unknown_mode_value`
- OUT: valid DecisionMode
- ROLE: Decision (output sanitization)
- FAIL: unknown value → policy fallback mode
