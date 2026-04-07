# AP Phase 6 — Foundation Hardening

> Status: COMPLETE
> Created: 2026-04-04
> Completed: 2026-04-04
> Goal: Close all gaps so AP's base OS is production-ready for real project work

---

## Priority 1 — Safety & Correctness (blocks real work)

### 1.1 Enforce supervisor approval gate
- **Problem:** `PolicySupervisor.require_approval_before_execute` is loaded from policy.json but never checked in code. Plans execute immediately without user consent.
- **Where:** `supervisor/loop.py`, `executor.py` (`_handle_supervisor_execute`)
- **Fix:** Check the flag before `run_plan()`. If true, return a "needs approval" response. Add `plan.status = "approved"` transition only after explicit user action.
- **Risk if skipped:** Supervisor runs terminal commands and writes files without user knowing.

### 1.2 Complete verification escalation
- **Problem:** `brain.py` detects low quality via verifier but `PolicyVerification.escalation_action` (e.g. "clarify") is logged, never applied. User gets the bad output anyway.
- **Where:** `brain.py` verify loop (around line 100-130)
- **Fix:** When `recommendation == "escalate"`, check `escalation_action` from policy. If "clarify" → replace output with a clarification request. If "retry" → already handled. If "fail" → return failure.
- **Risk if skipped:** Low-quality outputs silently reach the user.

### 1.3 Add filesystem.delete tool
- **Problem:** Policy defines permissions for `filesystem.delete` but no tool registers it. Planner can generate cleanup steps that fail.
- **Where:** `tools/mcp_filesystem.py`
- **Fix:** Add `@register_tool("filesystem.delete")` that calls MCP `filesystem.delete` or `filesystem.remove`. Respect policy permissions (already defined).
- **Risk if skipped:** Any plan that needs to replace or clean up files breaks.

---

## Priority 2 — Practicality (makes real work possible)

### 2.1 Terminal: switch from allowlist to denylist
- **Problem:** `_TERMINAL_ALLOWLIST` in `workers.py` is a frozen set of ~20 commands. Real projects need npm, pip, cargo, docker, curl, node, npx, go, rustc, and dozens more. The list keeps growing.
- **Where:** `supervisor/workers.py` (`_TERMINAL_ALLOWLIST`, `_run_terminal`)
- **Fix:** Replace with `_TERMINAL_DENYLIST` of dangerous commands (`rm -rf /`, `dd`, `mkfs`, `shutdown`, `reboot`, `kill -9 1`, `:(){ :|:& };:`, etc.) + dangerous patterns (pipe to `sh`/`bash` from curl). Allow everything else. Keep `terminal_timeout` as the safety net.
- **Risk if skipped:** Every new project type requires manually adding commands to the allowlist.

### 2.2 Progress streaming (SSE)
- **Problem:** Supervisor execution is pure request-response. A 10-step plan that takes 2 minutes shows nothing until done.
- **Where:** `main.py` (new endpoint), `supervisor/loop.py`
- **Fix:** Add `GET /supervisor/plans/{plan_id}/stream` SSE endpoint. The loop already calls `save_plan()` and `append_log()` after each step — emit an SSE event at those same points. Minimal change to loop: add an optional callback/event emitter.
- **Risk if skipped:** Bad UX for anything longer than 30 seconds. User thinks AP is frozen.

### 2.3 Request tracing
- **Problem:** No request IDs flow through the pipeline. When a 10-step plan fails, you correlate by timestamps in logs.
- **Where:** `brain.py`, `executor.py`, `supervisor/loop.py`, all log calls
- **Fix:** Generate `trace_id` in `brain.process()`, attach to `FormulaContext`, pass through every layer. Store in plan metadata and step logs. Add to all `logger.*` calls.
- **Risk if skipped:** Debugging multi-step failures is manual and slow.

---

## Priority 3 — Reliability (prevents regressions)

### 3.1 Core pipeline tests
- **Problem:** No tests for the formula layers. If decision, constraint, or executor regresses, nothing catches it.
- **Where:** New `tests/` files
- **Tests needed:**
  - `test_decision.py` — mock LLM, verify mode selection for different inputs
  - `test_constraint.py` — verify permissions, agent mode gates, capability filtering
  - `test_executor.py` — verify fallback paths, tool routing, mode handling
  - `test_policy_loader.py` — verify profile merging, default loading
  - `test_supervisor_loop.py` — mock workers, verify retry logic, dependency injection
- **Risk if skipped:** Any refactor can silently break core behavior.

### 3.2 MCP error handling at tool_executor level
- **Problem:** `_check_mcp_result` only exists in supervisor workers. The single-request path (`/ask`, `/process`) through `tool_executor.py` doesn't distinguish MCP inner errors from wrapper success.
- **Where:** `tool_executor.py`
- **Fix:** Move `_check_mcp_result` logic into `tool_executor.execute_tool()` so all paths benefit.
- **Risk if skipped:** Single-request tool calls can report "success" when the MCP tool actually failed.

---

## Priority 4 — Nice to have (future-proofing)

### 4.1 API authentication
- **Problem:** No auth on any endpoint. CORS is `*`. Fine for localhost but dangerous on any network.
- **Where:** `main.py`
- **Fix:** Add optional `AP_API_KEY` env var. If set, require `Authorization: Bearer {key}` header. Add to policy.json as `"api_auth": {"enabled": false, "provisional": true}`.
- **Risk if skipped:** Anyone on your network can execute commands through AP.

### 4.2 Align dead policy entries
- **Problem:** `system.execute` and `math.calculate` exist in policy permissions but have no registered tools. `filesystem.delete` was covered in 1.3.
- **Where:** `policy.json`, `tools/`
- **Fix:** Either register the tools or remove the dead policy entries. Clean governance = no confusion.
- **Risk if skipped:** Policy inspection shows capabilities that don't actually work.

### 4.3 Planner prompt wired through PolicyPrompts
- **Problem:** `planner.py` calls `_load_prompt("planner_system.md")` directly instead of going through `PolicyPrompts` like decision and executor do. Means planner doesn't get composed context (identity, memory contract, etc.).
- **Where:** `supervisor/planner.py`, `policy_loader.py`
- **Fix:** Add `PolicyPrompts.planner_system` that composes `core_identity.md` + `planner_system.md`. Use it in `decompose()`.
- **Risk if skipped:** Planner doesn't know AP's identity or memory contract. Minor but inconsistent.

---

## Implementation order

```
Phase 6A — Safety (do first, ~1 session)
  ├── 1.1 Approval gate
  ├── 1.2 Verification escalation
  └── 1.3 filesystem.delete tool

Phase 6B — Practicality (do second, ~1 session)
  ├── 2.1 Terminal denylist
  ├── 2.2 SSE progress streaming
  └── 2.3 Request tracing

Phase 6C — Reliability (do third, ~1 session)
  ├── 3.1 Core pipeline tests
  └── 3.2 MCP error handling unification

Phase 6D — Polish (do last, quick)
  ├── 4.1 API auth
  ├── 4.2 Dead policy cleanup
  └── 4.3 Planner prompt composition
```

## Final cleanup (post Phase 6)

All completed:
- `allow_uncontrolled_loops` now enforced — hard caps loops in supervisor (100 iter) and verifier (5 retries)
- `require_reason_in_output` now enforced — every ExecutionResult carries `decision_reason` in metadata
- Unused imports (`ExecutionPlan`, `SupervisorTrace`) removed from `main.py`
- Global error handlers added to `/process` and `/ask` — no more raw 500s
- Phase 4 (research depth) formally marked as absorbed into Phase 5 in integration doc

---

## Phase 6E — Performance & Intelligence (NVIDIA-inspired patterns) ✅ DONE

> Patterns adopted from NVIDIA Agent Performance Primitives, NeMo Guardrails, and Agent Hyperparameter Optimizer.
> No NVIDIA library dependencies — pure Python implementations of the concepts.

### 6E.1 Parallel subtask execution ✅
- **Pattern source:** NVIDIA Agent Performance Primitives (APP) — parallel execution
- **Where:** `supervisor/loop.py`
- **What changed:** Loop now finds "ready batches" (pending subtasks with all deps met). Single-task batches run inline. Multi-task batches run concurrently via `asyncio.gather()`. Controlled by `supervisor.parallel_subtasks` in policy.json (default: true). Unreachable subtasks (failed dependency) are auto-skipped.
- **Tests:** All 39 existing tests pass. Deterministic optimizer verifies batch scheduling.

### 6E.2 Content safety check ✅
- **Pattern source:** NVIDIA NeMo Guardrails — input/output rails
- **Where:** `constraint.py`, `schemas.py` (ConstraintResult), `policy.json` (`content_safety` section), `policy_loader.py` (PolicyContentSafety)
- **What changed:** Constraint layer now scans `user_input` for harmful patterns across 5 categories (malware, exploitation, weapons, self_harm, credential_theft). Defensive context words ("protect", "test", "fix") bypass the flag. Policy `content_safety.action` controls behavior: "block" (default) or "warn". New fields on ConstraintResult: `content_safety_flag`, `content_safety_category`. Wired into `brain.py` → `constrain()`.
- **Tests:** 3 new constraint tests: blocks harmful, allows clean, allows defensive context. All pass.

### 6E.3 Policy optimizer harness ✅
- **Pattern source:** NVIDIA Agent Hyperparameter Optimizer — auto-tune temperature, model, prompts
- **Where:** `tests/optimize_policy.py`
- **What it does:** CLI script with 3 modes:
  - `--deterministic` — tests constraint + verification layers without LLM calls
  - `--dry-run` — shows all 8 test cases × 15 variations = 120 runs
  - Full run — sweeps decision_temp, executor_temp, retry counts, quality thresholds through the live pipeline
- **Scoring:** 50% mode accuracy + 30% output quality + 20% speed. Reports comparison table with best recommendation.
- **Usage:** `python tests/optimize_policy.py --deterministic` (instant), `python tests/optimize_policy.py --section llm` (needs API key)

## What stays the same

- Three-layer architecture (Decision → Constraint → Execute)
- Policy governance model
- Memory pipeline
- Supervisor plan/execute/verify loop
- project.md living documentation
- All existing tools and MCP integrations
