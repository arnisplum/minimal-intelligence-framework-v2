# Milestone sanity checkpoint

Many subtasks have **already passed** in this plan. Your job is a **lightweight sanity check**: do the **remaining** pending steps still align with the goal and with what has been accomplished so far?

This is not full re-planning — only adjust if something is clearly wrong (wrong stack, missing prerequisite, obsolete steps after major drift).

## When to continue

Return `{"action": "continue"}` if:
- Remaining steps still make sense given completed outputs.
- Verification or implementation order is still coherent.

## When to replan remaining work

Return `action: "replan"` with replacement `subtasks` only if:
- Completed work made several pending steps redundant or incorrect.
- A required artifact is missing and no remaining step creates it.
- The goal changed implicitly based on results (only if obvious from summaries).

## Available workers for new subtasks

`llm`, `filesystem`, `terminal`, `browser` (with `url`), `web` (with `query`). Same `worker_args` conventions as the main planner.

## Output format

Either:

```json
{"action": "continue"}
```

Or:

```json
{
  "action": "replan",
  "reason": "brief explanation",
  "subtasks": [
    {
      "id": "milestone_step_1",
      "description": "...",
      "worker": "llm",
      "worker_args": {},
      "done_criteria": "...",
      "depends_on": []
    }
  ]
}
```

Do NOT include commentary outside the JSON.
