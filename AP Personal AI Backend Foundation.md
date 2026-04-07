# AP Personal AI Backend Foundation

## Purpose

Build a scalable Python backend for a personal AI system that can grow into a stronger business system later without forcing a rewrite.

The backend must stay:

* simple enough to build now
* modular enough to scale later
* clear enough to understand and maintain

---

## Core Principle

The backend is built around this formula:

**Output = Execute(Decision(M_relevant, T_clear, W, D))**

Where:

* **M** = Memory / Context
* **T** = Task
* **W** = Why / Purpose
* **D** = Definition of Done

The backend exists to turn these inputs into correct decisions and actions.

---

## Backend Responsibilities

The backend is responsible for:

* receiving user input
* building task context
* retrieving relevant memory
* deciding whether the task needs direct answer, memory, tool, or plan
* calling tools safely
* updating memory
* returning final result to the frontend

The backend is **not** responsible for a heavy UI. That belongs to the frontend.

---

## Design Goals

1. **Personal-first**

   * optimized for one user and evolving workflows
   * low friction and easy iteration

2. **Scalable foundation**

   * modules should be separable later
   * APIs should stay stable
   * avoid giant single files

3. **Minimal rewrite risk**

   * keep interfaces clean
   * separate reasoning, memory, and execution
   * prefer adding modules over replacing architecture

4. **Context-driven intelligence**

   * memory and intent shape decisions
   * tools are used only when needed

5. **Safe autonomy**

   * AI decides how to act
   * backend enforces boundaries

---

## Recommended Backend Stack

* **Language:** Python
* **API layer:** FastAPI
* **Memory files:** Markdown
* **Structured config / registry:** JSON
* **Tool execution:** Python scripts first
* **Optional later:** Rust helper tools for performance-critical tasks

---

## High-Level Architecture

```text
Frontend (TS)
    ↓
FastAPI Backend (Python)
    ↓
Decision Engine
    ↓
Memory + Tool Router + Tool Executor
    ↓
Final Result
```

---

## Core Backend Modules

### 1. `main.py`

Entry point for the backend application.

* starts FastAPI
* registers routes
* connects core services

### 2. `brain.py`

Main orchestration layer.

* coordinates the system
* uses the formula inputs
* decides what happens next

### 3. `decision.py`

Decision classifier.
Determines whether the current task needs:

* direct answer
* memory
* tool
* plan

### 4. `memory.py`

Memory manager.
Responsible for:

* loading relevant memory
* updating memory
* compressing memory
* removing noise

### 5. `tool_router.py`

Maps capability needs to tools.
AI should think in capabilities, not raw scripts.

Example:

* `web.search`
* `filesystem.read`
* `workspace.search.text`
* `system.inspect`

### 6. `tool_executor.py`

Runs actual tool calls.
Handles:

* script execution
* result capture
* errors
* validation

### 7. `rules.py`

Hard system boundaries.
Examples:

* no fake tool results
* risky actions require approval
* retry limits
* no uncontrolled loops

---

## Folder Structure

```text
backend/
  main.py
  brain.py
  decision.py
  memory.py
  tool_router.py
  tool_executor.py
  rules.py
  tool_registry.json
  tools/
    search_web.py
    read_file.py
    write_file.py
    run_command.py
  memory/
    global_memory.md
    project_memory.md
    task_frame.md
```

---

## Memory Model

Use Markdown for readable curated memory.

### `global_memory.md`

Cross-project stable context.

* user preferences
* long-term direction
* important global rules

### `project_memory.md`

Project-specific context.

* mission
* major decisions
* progress
* blockers

### `task_frame.md`

Current task context.

* what is being done now
* why it matters
* definition of done
* next step

Memory should store:

* purpose
* decisions
* outcome

Memory should avoid storing:

* trivial chat
* raw execution noise
* repeated confirmations

---

## Tool Model

AI should not directly think in script names.
It should think in capabilities.

### Flow

```text
Need → Capability → Tool → Script → Result
```

### Example

* Need: search current information
* Capability: `web.search`
* Tool: `exa_search`
* Script/backend: MCP or Python wrapper
* Result: search data returned to the AI

---

## Stable Interfaces (Important for Future Growth)

Keep these interfaces stable from the beginning.

### Decision Interface

Input:

* memory
* task
* why
* done

Output:

* direct
* memory
* tool
* plan

### Tool Interface

Input:

* capability
* args

Output:

* structured result
* success / failure
* metadata

### Memory Interface

Input:

* current task context
* outcome
* relevance

Output:

* updated memory
* compressed memory

If these stay clean, the backend can scale without major rewrites.

---

## Scalability Rules

To keep this personal system scalable:

1. avoid giant files
2. separate thinking from execution
3. separate memory from tool logic
4. keep capabilities abstract from tool implementations
5. keep APIs simple and stable
6. prefer composition over hard-coded chains
7. allow adding tools without changing core logic
8. allow upgrading internals without changing external behavior

---

## What Not to Do

* do not hard-code every workflow
* do not make one giant orchestrator file
* do not tie AI directly to raw script paths
* do not store raw chat as primary memory
* do not overbuild enterprise complexity too early

---

## MVP Priority

Build in this order:

### Phase 1

* backend structure
* memory files
* simple decision classifier
* 3 to 4 basic tools

### Phase 2

* real memory cleanup
* capability-based tool routing
* API endpoints for frontend

### Phase 3

* task planning mode
* better memory retrieval
* tool logs and observability

### Phase 4

* stronger business workflows
* more specialized tools
* optional service separation if needed

---

## Definition of Success for Backend v1

The backend is successful when it can:

* answer simple tasks directly
* use memory when needed
* use tools when needed
* preserve context without storing noise
* remain understandable and modular
* support future growth without architecture reset

---

## Hardcoding & Logic Control Rules (STRICT)

This project must NOT introduce hidden or unapproved logic.

### Rule 1 — No silent hardcoding

Do NOT hardcode:

* decision rules
* keyword triggers
* tool routing logic
* capability selection
* behavioral shortcuts

WITHOUT explicitly explaining it.

---

### Rule 2 — Mandatory explanation for any hardcoded logic

If you (Cursor) introduce ANY hardcoded logic, you MUST:

1. Clearly explain:
   * what is being hardcoded
   * why it is needed
   * what problem it solves
   * what alternative approaches exist

2. Mark it in code with:

```python
# ⚠️ HARDCODED LOGIC (REQUIRES APPROVAL)
```

Wait for approval before continuing if the logic affects:

* decision-making
* constraints
* tool usage
* execution flow

---

### Rule 3 — Prefer declarative over hardcoded

Instead of hardcoding behavior:

* Use config
* Use schemas
* Use structured inputs
* Use AI reasoning

Bad:

```python
if "search" in text:
    use_tool = True
```

Good:

Let `Decision()` determine if external verification is needed.

---

### Rule 4 — No hidden heuristics

Do NOT introduce:

* keyword lists as primary logic
* magic thresholds without explanation
* hidden fallback rules
* silent overrides

All heuristics must be:

* visible
* documented
* explainable

---

### Rule 5 — AI-first always

If a problem can be solved by semantic reasoning, do NOT replace it with hardcoded shortcuts.

---

### Rule 6 — Ask before simplifying logic

If you want to:

* simplify logic
* optimize behavior
* add shortcuts

You MUST ask:

> "Do you want this behavior hardcoded, or should AI handle it?"

---

### Rule 7 — Transparency over convenience

This system prioritizes:

* clarity
* control
* correctness

Over:

* quick hacks
* hidden logic
* silent assumptions

---

## One-Line Summary

Build a **modular Python backend** where AI uses memory, task, purpose, and done-state to make decisions, while the system provides stable tool routing, memory handling, and safe execution.
