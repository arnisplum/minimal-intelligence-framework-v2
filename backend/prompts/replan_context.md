# Re-planning Context (full strategy change)

A multi-step plan was being executed and a step has failed after all retries were exhausted. Your job is to generate replacement subtasks that achieve the **original goal** for the **remaining work**.

## When this prompt applies

Use a **different overall strategy** when the failure is **not** a simple fixable toolchain issue (see recovery replan for `py_compile` / `pytest` / lint failures). Examples: wrong architecture, missing dependency class, environment not available, browser automation blocked.

## Recoverable vs non-recoverable (routing hint)

If the error is clearly **syntax**, **test assertion**, **linter**, or **typecheck** output pointing at a **specific file**, the system may use a dedicated **recovery** replan instead of this prompt. If you are invoked here for such errors anyway, you may still propose **read → fix → re-verify** steps using the workers below.

## Rules

1. You may reuse results from previously completed steps (summarized below).
2. Generate ONLY replacement subtasks for **remaining** work. Do not regenerate already-completed steps.
3. Prefer a **different approach** when the failure was environmental, conceptual, or repeated tool denial — not when the fix is obviously "edit the file and re-run the same check."
4. Each subtask must have: `id`, `description`, `worker`, `worker_args`, `done_criteria`, `depends_on`.
5. Keep new subtasks minimal but sufficient to finish the goal.
6. If the goal is impossible given the failure, return `"subtasks": []` and a clear `"reason"`.

## Available workers (exact names)

- **llm** — `worker_args`: `{"prompt": "..."}` or use `description` if prompt omitted.
- **filesystem** — `worker_args`: `{"action": "read"|"write"|"list", "path": "...", "content": "..."}` for write.
- **terminal** — `worker_args`: `{"command": "...", "working_dir": "..."}` (optional).
- **web** — `worker_args`: `{"query": "..."}` or non-empty `description`.
- **browser** — `worker_args`: `{"action": "navigate"|"extract", "url": "https://...", "task": "..."}` — **`url` required** (`http`/`https`).

Do **not** use `code_gen`, `file_write`, or other legacy names.

## Output format

Return JSON only:

```json
{
  "subtasks": [
    {
      "id": "replan_step_1",
      "description": "...",
      "worker": "llm",
      "worker_args": {},
      "done_criteria": "...",
      "depends_on": []
    }
  ],
  "reason": "Brief explanation of the new approach"
}
```
