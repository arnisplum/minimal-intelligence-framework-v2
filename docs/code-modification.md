# Code Reasoning & Modification Intelligence

AP can reason about code changes, propose safe plans, and generate diffs —
all without automatically modifying files.

---

## Core Principle

**No code is modified without an approved plan.**

The flow is:
1. User requests a change
2. AP generates a structured plan
3. User reviews and approves (or gives feedback)
4. AP generates diffs for the approved plan
5. User applies or rejects the diffs

---

## How AP Decides Where to Change Code

### Implementation Point Detection

`find_implementation_points(feature_description)` uses:

1. **Subsystem matching** — maps the feature to known subsystems
   (memory, decision, constraint, executor, tools, pipeline)
2. **File index search** — finds files whose names match keywords
3. **Code analysis** — reads structure of relevant files via `code.analyze`
4. **LLM reasoning** — analyzes the structure and recommends specific
   files, functions, and insertion points

Output includes:
- Specific files and locations (function/class names)
- Whether new files are needed
- Architectural reasoning

### Change Planning

`generate_change_plan(task, memory_context)` produces:

1. **Summary** — one paragraph describing the change
2. **Files affected** — each file with action (modify/create/delete),
   specific functions/classes impacted, and what changes
3. **Implementation order** — numbered steps with dependencies
4. **Risks and edge cases** — what could break, what assumptions are made
5. **Architecture alignment** — confirms the change fits the core formula

### Diff Generation

`generate_diff(task, plan, target_files)` produces:

- Standard unified diff format (`--- a/` / `+++ b/`)
- Real line numbers from current file content
- Multiple hunks per file when needed
- Enough context lines for unambiguous application

---

## Pipeline Flow

```
User: "add logging to the constraint layer"
    ↓
Decision layer → mode=PLAN (code change detected)
    ↓
Constraint layer → allowed=True
    ↓
Executor → calls generate_change_plan()
    ↓
    ├── find_implementation_points() analyzes structure
    ├── reads relevant file contents
    └── LLM produces structured plan
    ↓
User sees plan → approves / gives feedback
    ↓
(Future) generate_diff() produces unified diffs
    ↓
User applies diffs
```

---

## Decision Routing

| User says...                              | Mode   | Why                           |
|-------------------------------------------|--------|-------------------------------|
| "add a field to schemas.py"               | plan   | Code modification             |
| "implement caching in the retriever"      | plan   | New feature in existing code  |
| "refactor the executor"                   | plan   | Structural code change        |
| "fix the memory router bug"               | plan   | Bug fix = code change         |
| "show me executor.py"                     | tool   | Read-only inspection          |
| "what does brain.py do"                   | tool   | Read-only understanding       |
| "how is the memory module organized"      | tool   | Structural analysis           |

The decision prompt explicitly guides the AI:
- Code change requests → plan mode
- Code reading requests → tool mode (code.read/analyze/metadata)
- Questions → direct or memory mode

---

## What AP Cannot Do Yet

- **Automatic file writing** — diffs are for review only
- **Multi-step execution** — plans describe steps, don't execute them
- **Test generation** — does not create tests for changes
- **Rollback** — no undo mechanism for applied changes

These are intentionally deferred to keep the system safe and inspectable.

---

## Architecture Alignment

The modification layer fits the core formula:

```
Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )
```

- **Decision** detects that a code change is needed → chooses PLAN mode
- **Constraint** verifies the plan is allowed (no governance violations)
- **Executor** calls `generate_change_plan()` → returns plan for review

The plan itself becomes a new input for the next cycle:
- User approves → new request → diff generation
- User gives feedback → refined plan

---

## Files

- `backend/code_modification.py` — planning, implementation detection, diff generation
- `backend/code_awareness.py` — file index, path resolution, navigation helpers
- `backend/executor.py` — plan mode handler (calls `generate_change_plan`)
- `backend/prompts/decision_system.md` — plan mode routing guidance

---

## Example Prompts

### Feature requests
- "add a vector database to the memory system"
- "implement rate limiting for the API"
- "add a new tool capability for image generation"

### Refactoring
- "refactor the executor to support async tool chains"
- "split brain.py into smaller modules"
- "move hardcoded constants to policy.json"

### Bug fixes
- "fix the memory router to handle empty sessions"
- "the constraint layer incorrectly blocks metadata queries"

### Architecture changes
- "add a caching layer between decision and constraint"
- "make the memory retriever support semantic search"
