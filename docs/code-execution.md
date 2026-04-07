# Controlled Code Execution

AP transitions from planning to execution through a controlled,
traceable, user-approved flow.

---

## Core Rule

**No code is modified without explicit user approval.**

---

## Approval Flow

```
1. User requests change
   → Decision: mode=PLAN
   → Executor: generate_change_plan() → save_plan()
   → Output: structured plan + plan_id

2. User says "approve" or "execute"
   → Decision: mode=EXECUTE
   → Executor: approve_plan() → generates diff preview
   → Output: unified diff for review

3. User says "apply" or "execute" again
   → Decision: mode=EXECUTE
   → Executor: execute_plan() → applies changes
   → Output: execution report (success/failure per file)
```

---

## Plan Lifecycle

| Status    | Meaning                                      |
|-----------|----------------------------------------------|
| pending   | Plan generated, awaiting approval            |
| approved  | Approved with diff, ready to apply           |
| executed  | Successfully applied to all files            |
| partial   | Some files modified, some failed             |

---

## Storage

All plans stored in `~/.ap/plans/`:

```
~/.ap/plans/
├── 20260401-193012-abc123.json     # plan data
├── backups/
│   └── 20260401-193012-abc123/     # pre-modification backups
│       ├── backend__executor.py.bak
│       └── backend__schemas.py.bak
└── logs/
    └── 20260401-193012-abc123.log.json  # execution log
```

### Plan JSON structure

```json
{
  "plan_id": "20260401-193012-abc123",
  "created_at": "2026-04-01T19:30:12.000Z",
  "status": "pending",
  "task": "add a priority field to DecisionResult",
  "plan": "### 1. Summary\n...",
  "files_read": ["backend/schemas.py"],
  "implementation_points": "...",
  "diff": null,
  "execution_log": null
}
```

---

## Safety Measures

### Before execution
1. Plan must exist and be in "approved" status
2. Diff must be generated and stored in the plan
3. All target files validated for existence

### During execution
4. Backup created for every file before modification
5. Changes applied file by file
6. Per-file success/failure recorded
7. LLM-based diff application handles imprecise line numbers

### After execution
8. Execution log saved separately for inspection
9. Plan status updated to "executed" or "partial"
10. Backups retained for manual rollback if needed

---

## Decision Routing

| User says                  | Mode    | What happens                    |
|----------------------------|---------|---------------------------------|
| "add logging to executor"  | plan    | Generate change plan            |
| "approve"                  | execute | Approve plan, generate diff     |
| "apply"                    | execute | Apply changes to files          |
| "execute plan abc123"      | execute | Execute specific plan           |
| "do it"                    | execute | Execute most recent pending     |
| "show me executor.py"      | tool    | Read file (no modification)     |
| "what is 3+4"              | direct  | Direct answer                   |

---

## Execution Logging

Every execution produces a log at `~/.ap/plans/logs/{plan_id}.log.json`:

```json
{
  "plan_id": "20260401-193012-abc123",
  "executed_at": "2026-04-01T19:35:00.000Z",
  "entries": [
    {
      "file": "backend/schemas.py",
      "action": "modify",
      "success": true,
      "backup": true,
      "resolved_path": "backend/schemas.py"
    }
  ],
  "summary": {
    "total": 1,
    "success": 1,
    "failed": 0
  }
}
```

---

## Rollback

Automatic rollback is not implemented yet. To manually rollback:

1. Find the backup: `~/.ap/plans/backups/{plan_id}/`
2. Backup files use `__` for path separators: `backend__executor.py.bak`
3. Copy the `.bak` file back to its original location

---

## Files

- `backend/code_execution.py` — plan persistence, approval, execution, logging
- `backend/code_modification.py` — plan generation, diff generation
- `backend/executor.py` — PLAN and EXECUTE mode handlers
- `backend/schemas.py` — DecisionMode.EXECUTE, plan_id field
- `backend/decision.py` — parses plan_id from LLM response
- `backend/constraint.py` — EXECUTE mode safety annotation
- `backend/prompts/decision_system.md` — execute mode routing guidance

---

## What AP Cannot Do Yet

- **Automatic rollback** — backups exist but rollback is manual
- **Partial diff application** — all-or-nothing per file currently
- **Conflict detection** — no check if file changed since plan was generated
- **Test execution** — no automated testing after changes

These are intentionally deferred. The priority is safe, traceable, user-controlled execution.
