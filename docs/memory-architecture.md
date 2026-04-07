# AP Memory System — Architecture Documentation

## Overview

The memory system provides structured, decision-driven memory for the AP backend.
It replaces the original flat `memory.py` module with a modular package that implements
project memory, system memory, personal memory, and a full engine pipeline.

Memory exists to produce **M_relevant** — the smallest useful context for each decision.
It is not a storage dump. It follows the core formula:

```
Output = Execute(Decision(M_relevant, T_clear, W, D))
```

All LLM model names and endpoints are configurable in `policy.json` under `llm_parameters`.
To switch to Ollama or any OpenAI-compatible provider, set `llm_base_url` and change model names.

---

## Folder Structure

### Code: `backend/memory/`

```
memory/
├── __init__.py              — public API surface
├── mem_config.py            — paths, constants, thresholds
├── llm.py                   — model-agnostic LLM helper (reads model from policy.json)
├── engine/
│   ├── observer.py          — captures pipeline results as Observations
│   ├── classifier.py        — LLM-driven classification (type, importance, sensitivity)
│   └── pipeline.py          — orchestrates observe → classify → route → compress → promote
├── storage/
│   ├── base.py              — generic file I/O (md, json, jsonl) with write mode support
│   ├── project.py           — project memory CRUD (main.md, chat_history, linked_files, etc.)
│   ├── system.py            — system scan + capabilities derivation
│   └── personal.py          — profile, preferences, timeline storage
├── routing/
│   └── router.py            — dispatches classified observations to correct storage
├── retrieval/
│   └── retriever.py         — builds M_relevant with retrieval order and budget
├── compression/
│   └── compressor.py        — LLM-driven raw → compact summaries
└── promotion/
    └── promoter.py          — promotes important observations between memory layers
```

### Data: `~/.ap/memory/`

```
~/.ap/memory/
├── project/
│   └── default/
│       ├── main.md                  — rewrite-based working truth
│       ├── compact_history.md       — regenerated phase summaries
│       ├── linked_files.md          — important file references
│       ├── task_frame.md            — current task (ephemeral, rewritten each request)
│       ├── chat_history/
│       │   ├── raw/                 — append-only JSONL per session
│       │   └── compact/             — LLM-compressed summaries per session
│       └── attachments/
│           └── index.jsonl          — structured file registry
├── system/
│   ├── identity.md                  — machine name, user, environment type
│   ├── hardware.json                — CPU, RAM, GPU, storage
│   ├── os.json                      — OS name, version, kernel, arch
│   ├── runtime.json                 — Python version, Node version, packages
│   ├── tools.json                   — installed CLIs (git, docker, ffmpeg, etc.)
│   ├── models.json                  — available AI models (OpenAI, Ollama)
│   ├── environment.json             — home, shell, important paths
│   ├── capabilities.json            — derived booleans (has_gpu, can_run_local_llm, etc.)
│   └── scan_history.md              — timestamps of scans
└── personal/
    ├── profile/
    │   ├── identity.md              — who the user is
    │   └── core_context.md          — preferences, system identity context
    ├── preferences/
    │   ├── favorites.jsonl          — curated items
    │   ├── likes.jsonl              — liked content
    │   └── tools_preferences.jsonl  — tool preferences
    ├── timeline/
    │   └── YYYY-MM-DD.jsonl         — daily activity logs (append-only)
    └── memory_rules.md              — personal memory discipline rules
```

---

## Key Modules

### mem_config.py

Single source of truth for all memory paths and constants.

- `MEMORY_BASE` — root data directory (default `~/.ap/memory`, override via `AP_MEMORY_BASE` env var)
- `DEFAULT_PROJECT` — current project name (default `"default"`, override via `AP_MEMORY_PROJECT`)
- `RAW_CHAT_COMPRESS_THRESHOLD_CHARS` — triggers compression when raw chat exceeds this (8000)
- `RETRIEVAL_CHAR_BUDGET` — max chars loaded into M_relevant (12000)
- `PROMOTION_IMPORTANCE_THRESHOLD` — minimum importance score for promotion (0.6)

### llm.py

Model-agnostic LLM helper used by classifier, compressor, and promoter.

- Reads `memory_model`, `memory_temperature`, and `llm_base_url` from `policy.json`
- `llm_json(system_prompt, user_prompt)` — returns parsed JSON dict
- `llm_text(system_prompt, user_prompt)` — returns plain text string
- Supports OpenAI, Ollama, vLLM, or any OpenAI-compatible endpoint

### storage/base.py

Generic file operations respecting write modes:

- `read_md / write_md` — rewrite mode (current truth files)
- `append_md` — append mode (logs)
- `read_json / write_json` — JSON files
- `read_jsonl / append_jsonl / edit_jsonl` — JSONL structured data with id-based edit/delete

### storage/project.py

Project memory CRUD. Each function maps to a specific file and write mode:

- `get_main / set_main` — rewrite `main.md`
- `get_compact_history / set_compact_history` — regenerate `compact_history.md`
- `append_raw_chat / get_raw_chat` — append to `chat_history/raw/{session}.jsonl`
- `get_compact_chat / set_compact_chat` — regenerate `chat_history/compact/{session}.md`
- `update_task_frame / get_task_frame` — rewrite ephemeral `task_frame.md`
- `get_linked_files / set_linked_files` — edit `linked_files.md`
- `get_attachments / add_attachment` — edit `attachments/index.jsonl`

### storage/system.py

System environment scan using `platform`, `shutil.which`, and minimal `subprocess`.

- `run_scan()` — detects OS, hardware, runtime, tools, models, environment; derives capabilities
- `get_capabilities()` — returns dict of boolean capabilities (e.g. `has_gpu`, `can_run_local_llm`)
- `is_scan_done()` — checks if initial scan has been performed
- Runs automatically on first backend startup; skips on subsequent starts

### storage/personal.py

Three-layer personal memory with distinct behaviors:

- **Profile** (rewrite): `get_identity / set_identity`, `get_core_context / set_core_context`
- **Preferences** (edit): `get_preferences / add_preference / remove_preference` per category
- **Timeline** (append-only): `append_timeline / get_timeline` — daily JSONL logs, NOT used in default retrieval

---

## Memory Engine Pipeline

After each request completes, `brain.py` calls `observe_and_process()`.

```
observe → classify → route → compress → promote
```

### 1. Observer (engine/observer.py)

Captures: user_input, intent_summary, mode_used, capability_used, ai_output, success, confidence, timestamp, session_id.

### 2. Classifier (engine/classifier.py)

LLM-driven. Returns:
- `memory_type` — project / personal / system / ignore
- `importance` — 0.0 to 1.0
- `sensitivity` — normal / personal / sensitive / restricted
- `promotion_candidate` — boolean
- `summary` — one-line extraction of what matters

Trivial greetings and noise are classified as "ignore" and never stored.

### 3. Router (routing/router.py)

Based on classification:
- If `ignore` with importance < 0.2 → no write
- Otherwise → appends to raw chat history with classification metadata

### 4. Compressor (compression/compressor.py)

Triggered when raw chat for a session exceeds `RAW_CHAT_COMPRESS_THRESHOLD_CHARS`.
Uses LLM to produce a compact summary preserving decisions, goals, constraints, results.
Removes repetition, filler, greetings, debug noise.

### 5. Promoter (promotion/promoter.py)

Checks if observation should be promoted to higher-value memory:
- Requires `promotion_candidate = true` AND `importance >= PROMOTION_IMPORTANCE_THRESHOLD`
- Uses LLM to decide what to promote and where
- Can update `main.md` (project decisions) and `linked_files.md` (file references)
- Does NOT promote weak or one-time signals

---

## Retrieval (retrieval/retriever.py)

Builds M_relevant following a priority order with a character budget:

1. **Personal profile** — always loaded (small, stable)
2. **Project main.md** — working truth (highest priority)
3. **Task frame** — current task context
4. **Linked files** — loaded if task mentions files/documents
5. **Compact chat** — recent session context
6. **Compact history** — loaded if budget allows
7. **System capabilities** — loaded if task involves tools/execution
8. **Preferences** — loaded if task involves personal context

**Stop rule**: stops when budget is exhausted. Prefers compact over raw.
Raw chat history is never loaded by default.

---

## Write Modes

| Mode | Files | Behavior |
|------|-------|----------|
| Rewrite | main.md, identity.md, core_context.md, task_frame.md | Overwrite with current truth |
| Append | raw chat history, timeline logs, scan history | Never delete, only add |
| Edit | favorites, linked_files, attachment index, preferences | Add/modify/remove entries by id |
| Regenerate | compact_history.md, compact chat summaries, capabilities | Derived outputs rebuilt from source |

---

## Integration Points

### brain.py

- Calls `update_task_frame()` before each request
- Calls `retrieve_relevant_memory()` to build M_relevant
- Calls `observe_and_process()` after pipeline completion (fire-and-forget)

### main.py

- Calls `ensure_structure()` on startup to create directory tree
- Calls `run_system_scan()` on first startup if no system memory exists

### policy.json

- `memory_model` — which LLM model memory operations use
- `memory_temperature` — temperature for memory LLM calls
- `llm_base_url` — null for OpenAI, or URL for Ollama/other providers

---

## Model Configuration

All LLM calls (decision, executor, memory) read their model name from `policy.json`.
No model names are hardcoded anywhere in the codebase.

To switch models, edit `policy.json`:

```json
"decision_model": { "value": "gpt-5.4" },
"memory_model": { "value": "gpt-4o-mini" },
"llm_base_url": { "value": null }
```

To use Ollama:

```json
"decision_model": { "value": "llama3:70b" },
"memory_model": { "value": "llama3:8b" },
"llm_base_url": { "value": "http://localhost:11434/v1" }
```

---

## Known Limitations / TODO

- **No multi-project switching** — only "default" project active; structure supports multiple
- **No semantic/vector search** — retrieval uses keyword signals, not embeddings
- **No timeline habit detection** — timeline is stored but patterns not yet extracted
- **No preference auto-discovery** — preferences require explicit user signal
- **No memory garbage collection** — raw history grows indefinitely
- **Compression is session-scoped** — cross-session compression not implemented
- **System scan is startup-only** — no incremental re-scan on tool/model changes yet
- **Classification prompt is English-only** — works but could be optimized per language
