# brain.py — Pipeline Orchestrator

File: `backend/brain.py`

---

### process(request)

- IN: raw user request (text, session_id, optional why/goal metadata)
- DOES: runs the full pipeline — updates task frame first, then loads memory (so memory includes current task), assembles (M, T, W, G), calls Decision, calls Constraint, calls Executor, bundles everything into a trace
- OUT: PipelineTrace with request, context, decision, constraint, and execution visible
- ROLE: wires understand → decide → constrain → execute
- FAIL: individual layer failures flow through the trace unchanged; brain itself has no fallback
