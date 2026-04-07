# constraint.py — Control Surface

File: `backend/constraint.py`

---

### LOW_CONFIDENCE_THRESHOLD (constant)

- VALUE: 0.4
- ROLE: named threshold for flagging low-confidence decisions; used instead of inline magic numbers

---

### BUILDABLE_KEYWORDS, EXTERNAL_KEYWORDS, UNREALISTIC_KEYWORDS (constants)

- VALUES: keyword tuples used by _classify_feasibility to categorize missing capabilities
- ROLE: classification signal, never enforcement

---

### _classify_feasibility(capability)

- IN: capability name string
- DOES: checks name against keyword lists to classify as "buildable", "external_system", or "unrealistic"; defaults to "buildable" if no match
- OUT: one of three feasibility strings
- ROLE: Constrain (informational signal for executor/mission control)
- FAIL: cannot fail — always returns a string

---

### constrain(decision, rules, permissions, capabilities)

- IN: DecisionResult + system rules + permission policy + capability registry
- DOES: checks decision against system boundaries without rewriting the mode:
  1. is this mode blocked by policy? → allowed=false
  2. if tool mode with a capability: is it available? is approval needed?
  3. if tool mode without a capability: notes it, does not suggest one, marks unresolved=true
  4. if preferred capability unavailable: marks unresolved=true, classifies feasibility, but does NOT set allowed=false (missing ≠ forbidden)
  5. if plan mode: notes step limit
  6. if tool mode: notes fabrication is forbidden
  7. always preserves original_mode and original_intent from the decision
  8. flags low_confidence_flag if decision.confidence < LOW_CONFIDENCE_THRESHOLD
  9. sets feasibility only when a preferred capability is unavailable
- OUT: ConstraintResult (allowed, allowed_capabilities, approval_required, reason, original_mode, original_intent, unresolved, low_confidence_flag, feasibility)
- ROLE: Constrain(Decision, R, P, A) — determines what is allowed
- FAIL: pure function, no external calls, cannot fail

Key: constraint never contains final_mode or fallback_mode. It only says YES or NO, preserves AI context, and surfaces feasibility signal for downstream layers.
