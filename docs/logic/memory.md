# memory.py — Memory Manager

File: `backend/memory.py`

---

### load_relevant_memory()

- IN: nothing (reads from disk)
- DOES: loads global_memory.md, project_memory.md, task_frame.md; assembles them into one string with section headers
- OUT: combined memory string the Decision layer uses as M
- ROLE: supplies M (memory) to the formula
- FAIL: missing files are silently skipped; returns empty string if no memory exists

---

### update_task_frame(task, why, goal, next_step)

- IN: current task text, optional why, goal, next_step
- DOES: writes the ephemeral task_frame.md with current context so future requests have it as memory
- OUT: nothing (writes to disk)
- ROLE: maintains M for future pipeline runs
- FAIL: creates directory if missing; standard file-write errors

---

### append_to_project_memory(entry)

- IN: a meaningful text entry to persist
- DOES: appends the entry to project_memory.md
- OUT: nothing (writes to disk)
- ROLE: grows persistent project memory (M)
- FAIL: standard file-write errors
