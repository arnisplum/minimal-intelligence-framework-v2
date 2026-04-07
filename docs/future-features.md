# Future Features — AP Roadmap

Items listed here are acknowledged architectural needs, not yet implemented.

---

## Multi-Query Batching

**Problem:** The pipeline processes one intent per request. If the user sends
multiple questions in a single message ("show me executor.py / read the retriever /
how many lines is schemas.py"), only the first is handled — the rest are acknowledged
but not executed.

**Solution direction:**
- Detect multi-intent input in the Decision layer
- Split into separate sub-requests
- Execute each through the full pipeline independently
- Combine results into a single response

**Priority:** Medium — current workaround is one question per message.

---

## Automatic Rollback

**Problem:** The execution system creates backups before modifying files, but
rollback is manual (copy `.bak` file back to original location).

**Solution direction:**
- Add `rollback_plan(plan_id)` to `code_execution.py`
- Restore all files from `~/.ap/plans/backups/{plan_id}/`
- Update plan status to "rolled_back"

**Priority:** Medium — backups exist, just needs automation.

---

## Conflict Detection

**Problem:** No check if a file changed between plan generation and execution.
If someone edits a file after the plan is created, the diff may apply incorrectly.

**Solution direction:**
- Store file hashes at plan generation time
- Compare hashes before execution
- Warn or block if files have changed

**Priority:** Medium.

---

## Richer Tree-sitter Tools

**Problem:** `get_symbols`, `find_usage`, `find_text`, `analyze_complexity` are
disabled due to `tree-sitter` 0.25.x API incompatibility.

**Solution direction:**
- Wait for `mcp-server-tree-sitter` to update for tree-sitter 0.25+
- Or pin to an older tree-sitter version
- Re-enable `code.symbols`, `code.search`, `code.usage` once stable

**Priority:** High — would significantly improve code reasoning.

---

## Vector/Semantic Memory Search

**Problem:** Memory retrieval uses keyword matching and ordered loading.
No semantic similarity search.

**Solution direction:**
- Add a vector database (e.g. ChromaDB, Qdrant, or FAISS)
- Embed memory entries at write time
- Retrieve by semantic similarity instead of keyword

**Priority:** High — would make memory much smarter.

---

## Test Execution After Changes

**Problem:** After applying code changes via the execute pipeline, there is
no automated test run to verify nothing broke.

**Solution direction:**
- Detect if the project has a test suite
- Run tests after execution
- Include test results in the execution log
- Optionally auto-rollback on test failure

**Priority:** Low — project has no test suite yet.

---

## Multi-Step Plan Execution

**Problem:** Plan mode generates a plan with ordered steps, but execution
treats the entire diff as one atomic operation. No step-by-step execution
with intermediate validation.

**Solution direction:**
- Split diff into ordered steps
- Execute one step at a time
- Validate after each step
- Allow partial rollback

**Priority:** Low — current atomic execution works for most changes.

---

## Chat History Pagination in GUI

**Problem:** The Tkinter GUI loads all chat in memory. Long sessions may
become slow.

**Solution direction:**
- Limit visible history
- Add scroll-to-load-more
- Or switch to a web-based frontend

**Priority:** Low.

---

## Web Frontend

**Problem:** Tkinter is functional but limited. No markdown rendering,
no syntax highlighting, no mobile access.

**Solution direction:**
- Build a simple web UI (React, Svelte, or plain HTML)
- Connect to the same `/process` API
- Render markdown and code blocks properly

**Priority:** Medium — would significantly improve usability.

---

## Scheduled automations (Phase 10)

**Design:** [AP update/phase-10-scheduled-automations.md](AP%20update/phase-10-scheduled-automations.md)

Cron/systemd/APScheduler triggers that call AP unattended (morning briefing, weekly scrapes, etc.), writing into the Obsidian vault via the same Phase 9 tools.
