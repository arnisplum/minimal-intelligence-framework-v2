# Code Awareness

AP can read, inspect, and reason about its own codebase.
This is built on three stable tree-sitter MCP capabilities.

---

## What AP Can Do

### Read source files

AP can read any file in the registered project and explain what it does.
It sees the real code — it does not guess or fabricate.

**Example prompts:**
- "Show me brain.py"
- "What does the executor do?"
- "Read the decision system prompt"
- "What's in backend/memory/retrieval/retriever.py?"

**Capability used:** `code.read`

### Analyze project structure

AP can describe the overall project layout — languages used, file counts,
directory organization — or get the structural outline (AST) of a single file.

**Example prompts:**
- "What's the project structure?"
- "How is the backend organized?"
- "Analyze the structure of constraint.py"
- "What are the main modules in this project?"

**Capability used:** `code.analyze`

### Check file metadata

AP can quickly check a file's language, size, and line count without
reading its full content.

**Example prompts:**
- "How many lines is executor.py?"
- "How big is brain.py?"
- "What language is treesitter_config.yaml?"

**Capability used:** `code.metadata`

---

## Stable Capabilities (v1)

| Capability      | Maps to               | What it does                                      |
|-----------------|-----------------------|---------------------------------------------------|
| `code.read`     | tree-sitter `get_file`         | Read file contents (optional line range)  |
| `code.analyze`  | tree-sitter `get_ast` / `analyze_project` | AST of one file, or project overview |
| `code.metadata` | tree-sitter `get_file_metadata`| File language, size, line count           |

All are read-only. No side effects. No approval required.

---

## Higher-Level Wrappers

`backend/code_awareness.py` provides four Python functions that any
backend module can import:

| Function                            | Calls            | Purpose                                |
|-------------------------------------|------------------|----------------------------------------|
| `analyze_project_structure()`       | `code.analyze`   | Whole-project overview                 |
| `analyze_file_structure(path)`      | `code.analyze`   | AST of a single file                   |
| `read_code_file(path, ...)`         | `code.read`      | Read file with optional line range     |
| `get_code_file_metadata(path)`      | `code.metadata`  | Quick file info without reading        |

These wrappers hide MCP details and path resolution.

---

## What Is Intentionally NOT Enabled

The following tree-sitter tools exist but are not wired as capabilities:

| Tool               | Why disabled                                                    |
|--------------------|-----------------------------------------------------------------|
| `get_symbols`      | Crashes — `tree-sitter` 0.25.x Query API breaking change       |
| `find_text`        | Too slow on large projects (no index, scans all files)          |
| `find_usage`       | Same Query API crash as `get_symbols`                           |
| `analyze_complexity` | Same Query API crash                                          |

These will be re-enabled when `mcp-server-tree-sitter` is updated to
work with `tree-sitter` >=0.25 and performance is verified.

See `docs/tree-sitter-integration.md` for full dependency and fix details.

---

## Path Format

Paths are **relative to the project root**:

- `backend/brain.py`
- `backend/memory/retrieval/retriever.py`
- `chat_gui.py`
- `docs/code-awareness.md`

NOT absolute paths like `/home/arnis/Documents/.../backend/brain.py`.

The path adapter (`_resolve_path` in `tools/mcp_treesitter.py`) handles
conversion to absolute internally.

---

## How AP Chooses Code Tools

The decision layer prompt tells the AI:

1. When the user asks about the codebase → prefer `code.*` capabilities
2. `code.read` for reading file contents
3. `code.analyze` for structure and organization questions
4. `code.metadata` for quick size/language checks
5. Do not guess or fabricate code — read it

The AI will not default to "clarify" when the user clearly wants code info.
