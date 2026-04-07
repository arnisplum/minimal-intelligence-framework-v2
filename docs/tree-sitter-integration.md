# Tree-sitter MCP Integration

## Status: Stabilizing

Three capabilities are live and tested. Richer structural analysis tools
are blocked by a dependency compatibility issue and must not be re-enabled
until that is resolved.

---

## Startup Sequence

Handled in `main.py → _connect_mcp_servers()`:

1. **Connect** — `mcp.connect_stdio("treesitter", command="mcp-server-tree-sitter")`
2. **Configure** — `configure(treesitter_config.yaml)` — loads scan exclusions, cache settings, file-size limits
3. **Register project** — `register_project(TREESITTER_MCP_PROJECT_DIR)` — tells tree-sitter which directory to treat as the codebase

All three steps must succeed for code.* capabilities to work.
If `TREESITTER_MCP_PROJECT_DIR` is not set in `.env`, the server is skipped entirely.

---

## Live Capabilities

| Capability      | MCP Tool            | What it does                                       |
|-----------------|---------------------|----------------------------------------------------|
| `code.analyze`  | `analyze_project`   | High-level project structure (languages, files)     |
| `code.analyze`  | `get_ast`           | AST of a single source file (when path is provided) |
| `code.read`     | `get_file`          | Read source file contents (optional line range)     |
| `code.metadata` | `get_file_metadata` | File metadata: language, size, line count           |

All are read-only. No approval required.

---

## Path Handling

Tree-sitter resolves `file_path` arguments relative to the process CWD,
**not** the registered project root. This is unreliable, especially when
the project path contains spaces.

**Solution**: All path resolution is centralized in one function:

```
tools/mcp_treesitter.py → _resolve_path(relative_or_absolute)
```

Rules:
- Empty string → returned as-is (caller decides meaning)
- Already absolute → returned as-is
- Relative → joined with `_PROJECT_ROOT` (set during `register_project()`)

No other code in the bridge touches paths. If the MCP server fixes its
relative-path resolution in a future version, this adapter can be simplified
to a pass-through.

---

## Scan Exclusions

Configured via `backend/treesitter_config.yaml`:

```yaml
security:
  excluded_dirs:
    - .git
    - node_modules
    - __pycache__
    - .venv
    - dist
    - build
    - .mypy_cache
    - .pytest_cache
    - .ruff_cache
```

The default tree-sitter config only excludes `.git`, `node_modules`, `__pycache__`.
Without the extended exclusions, `analyze_project` and `find_text` scan
virtual environments and build artifacts, causing severe slowdowns or timeouts.

---

## Broken Capabilities (NOT Registered)

These MCP tools exist on the server but are not wired as capabilities.

### `get_symbols` — BROKEN

- **Error**: `'tree_sitter.Query' object has no attribute 'captures'`
- **Cause**: `tree-sitter` Python package v0.25.x changed the Query API.
  The `captures()` method was renamed or restructured.
  `mcp-server-tree-sitter` 0.5.1 has not been updated to match.
- **Impact**: Cannot extract function/class/variable lists from files.
- **Would enable**: `code.symbols` capability

### `find_text` — FUNCTIONAL BUT TOO SLOW

- **Behavior**: Works correctly on small projects. On this project (~400k lines
  including dependencies), scans take 30+ seconds even with exclusions.
- **Cause**: No index — performs full text scan across all project files.
- **Impact**: Unusable for interactive queries.
- **Would enable**: `code.search` capability

### `find_usage` — BROKEN

- **Error**: Same `tree_sitter.Query` API breakage as `get_symbols`.
- **Impact**: Cannot find where a symbol is used across files.
- **Would enable**: `code.usage` capability

### `analyze_complexity` — BROKEN

- **Error**: Same `tree_sitter.Query` API breakage.
- **Impact**: Cannot compute complexity metrics for files.

---

## Dependency Versions

Installed via `pipx install mcp-server-tree-sitter`:

| Package                    | Version | Notes                                      |
|----------------------------|---------|--------------------------------------------|
| `mcp-server-tree-sitter`   | 0.5.1   | MCP server wrapper                         |
| `tree-sitter`              | 0.25.2  | Core parser library — **API breaking**     |
| `tree-sitter-language-pack`| 1.4.1   | Language grammars (Python, JS, etc.)        |

The root issue is that `mcp-server-tree-sitter` 0.5.1 was written for
`tree-sitter` <0.24 which had `Query.captures()` returning a list.
In 0.25.x the Query API was restructured.

---

## What Must Be Fixed Before Re-Enabling Richer Tools

1. **Upstream fix**: `mcp-server-tree-sitter` must update its query code
   to work with `tree-sitter` >=0.25. Track the project's issue tracker.

2. **Alternative**: Pin `tree-sitter` to 0.23.x or 0.24.x inside the pipx
   environment. This may fix the API but could break language-pack compat.
   Test before committing.

3. **Performance**: Even after the API fix, `find_text` needs either:
   - An index/cache for full-text search, OR
   - Smarter file filtering at the query level (e.g. restrict to `*.py`)

4. **Verification**: Before registering `code.symbols`, `code.search`,
   or `code.usage` as capabilities, each must pass a simple smoke test:
   - `code.symbols` on `backend/brain.py` returns function list
   - `code.search` for `"async def"` completes in <5 seconds
   - `code.usage` for `"execute"` returns file locations

Do not expand the capability surface until all four conditions are met.

---

## Configuration Files

| File                            | Purpose                                  |
|---------------------------------|------------------------------------------|
| `backend/config.py`            | Env vars: command, args, project dir     |
| `backend/.env`                  | Actual values for this machine           |
| `backend/treesitter_config.yaml`| Exclusions, cache, file-size limits      |
| `backend/tools/mcp_treesitter.py`| Bridge module with path adapter        |
| `backend/main.py`              | Startup: connect → configure → register  |
| `backend/policy.json`          | Capability governance (enabled/disabled) |
| `backend/tool_registry.json`   | Capability metadata for inspection       |
