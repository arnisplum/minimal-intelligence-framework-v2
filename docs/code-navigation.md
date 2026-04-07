# Code Navigation Intelligence

AP can navigate the codebase like an engineering partner —
understanding bare filenames, subsystem layout, and architecture questions.

---

## Path Resolution

The path resolver (`code_awareness.resolve_file_path`) accepts fuzzy input
and finds the correct project-relative path.

### Resolution flow

1. **Exact match** — query matches a file in the index directly
2. **Common prefixes** — try `backend/`, `backend/memory/`, `docs/`, etc.
3. **Extension guessing** — try `.py`, `.md`, `.json`, `.yaml`
4. **Fuzzy match** — basename or stem match, substring match
5. **Auto-select** — if exactly one match, use it automatically
6. **Ambiguous** — if multiple matches, return candidates for the AI to present

### Examples

| Input              | Resolved to                                    | Method       |
|--------------------|------------------------------------------------|--------------|
| `executor.py`      | `backend/executor.py`                          | prefix       |
| `brain`            | `backend/brain.py`                             | prefix + ext |
| `retriever`        | `backend/memory/retrieval/retriever.py`        | fuzzy stem   |
| `router`           | `backend/memory/routing/router.py`             | fuzzy stem   |
| `schemas.py`       | `backend/schemas.py`                           | prefix       |
| `compressor`       | `backend/memory/compression/compressor.py`     | fuzzy stem   |
| `chat_gui.py`      | `chat_gui.py`                                  | exact        |
| `decision_system`  | `backend/prompts/decision_system.md`           | fuzzy stem   |

### File index

Built at startup by walking the project tree. Excludes:
`.git`, `node_modules`, `__pycache__`, `.venv`, `dist`, `build`,
`.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `.cursor`

---

## Repo Navigation Helpers

`backend/code_awareness.py` provides four architecture-level functions:

### `summarize_subsystem(query)`

Accepts a subsystem name or descriptive query and returns a structured
summary with description, file count, and key files.

Known subsystems: `memory`, `decision`, `constraint`, `executor`, `tools`, `pipeline`

Also matches aliases: "mcp" → tools, "brain" → pipeline, "rules" → constraint, etc.

### `map_backend_architecture()`

Returns a high-level map of all subsystems with file counts and the core formula.

### `map_memory_architecture()`

Returns a detailed breakdown of the memory module directory structure.

### `find_integration_points(feature)`

Finds where a feature/module connects to the rest of the system by
reading Python files and extracting import statements.

---

## How AP Decides What To Use

| Question type                    | Capability     | Example                              |
|----------------------------------|----------------|--------------------------------------|
| "Show me a file"                 | `code.read`    | "show me executor.py"                |
| "What does X do?"               | `code.read`    | "what does the constraint layer do"  |
| "How is X organized?"           | `code.analyze` | "how is the memory module organized" |
| "What's the project structure?" | `code.analyze` | "project structure"                  |
| "How big/many lines is X?"      | `code.metadata`| "how many lines is brain.py"         |
| "What language is X?"           | `code.metadata`| "what language is config.yaml"       |

The AI passes **bare filenames** — the path resolver finds the right file.
The AI does not need to know full directory paths.

---

## What AP Cannot Do Yet

These require richer tree-sitter tools that are currently disabled:

- **Symbol extraction** — "list all functions in brain.py" (needs `get_symbols`)
- **Code search** — "find all uses of execute_tool" (needs `find_text` / `find_usage`)
- **Complexity analysis** — "which file is most complex" (needs `analyze_complexity`)

See `docs/tree-sitter-integration.md` for the dependency issues blocking these.

---

## Example Prompts AP Handles Well

### Bare filename queries
- "show me brain.py"
- "read the retriever"
- "what's in the compressor"
- "show executor"

### Subsystem queries
- "how is the memory module organized"
- "explain the constraint layer"
- "what files are in the tools subsystem"

### Architecture questions
- "what's the project structure"
- "how is the backend organized"
- "map the backend architecture"

### File info
- "how many lines is schemas.py"
- "how big is executor.py"
- "what language is policy.json"

### Integration questions
- "how does the memory module connect to the rest of the system"
- "what does brain.py import"
