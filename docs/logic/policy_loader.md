# policy_loader.py — Policy Gateway

File: `backend/policy_loader.py`

---

### PolicyRules (class)

- IN: system_rules section of policy.json
- DOES: exposes typed fields — no_fabricated_tool_results, max_tool_retries, max_plan_steps, allow_uncontrolled_loops, require_reason_in_output
- OUT: static attributes used by rules.py
- ROLE: bridge between policy.json and R
- FAIL: missing key → KeyError at startup (system refuses to start)

---

### PolicyPermissions (class)

- IN: permissions section of policy.json
- DOES: exposes frozen sets — approval_required, inform_after, blocked_modes
- OUT: static attributes used by rules.py
- ROLE: bridge between policy.json and P
- FAIL: missing key → KeyError at startup

---

### PolicyCapabilities (class)

- IN: capabilities section of policy.json
- DOES: exposes is_enabled(family) and all_entries() for reading which capabilities are on/off
- OUT: bool per capability, dict of all
- ROLE: bridge between policy.json and A
- FAIL: unknown capability → false

---

### PolicyFallbacks (class)

- IN: fallback_behavior section of policy.json
- DOES: resolves each fallback key (on_blocked_mode, on_unavailable_capability, on_decision_error, on_unresolved_tool, on_unknown_mode_value) to a valid DecisionMode
- OUT: typed fallback modes used by decision.py and executor.py
- ROLE: defines what happens when the pipeline hits a wall
- FAIL: invalid mode value → ValueError at startup (system refuses to start with bad fallback config)

---

### PolicyLLM (class)

- IN: llm_parameters section of policy.json
- DOES: exposes decision_model, decision_temperature, executor_temperature
- OUT: model name and temperature floats used by decision.py and executor.py
- ROLE: controls LLM behavior without hardcoding in code
- FAIL: missing key → KeyError at startup

---

### PolicyPrompts (class)

- IN: prompt files in prompts/ directory
- DOES: loads decision_system.md and executor_system.md at import time
- OUT: system prompt strings used by decision.py and executor.py
- ROLE: externalizes AI instructions from code
- FAIL: missing prompt file → FileNotFoundError at startup (system refuses to start)
