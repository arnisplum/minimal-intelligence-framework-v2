# tools/ — MCP Bridge Modules

Files: `backend/tools/mcp_web_search.py`, `backend/tools/mcp_filesystem.py`

---

### web_search(query) — capability: web.search

- IN: query string
- DOES: calls Exa MCP server tool `web_search_exa` via mcp_client adapter
- OUT: dict with success, result (search results text), error
- ROLE: Execute (tool) — bridges capability to MCP
- FAIL: MCP server not connected → error; MCP call fails → error from adapter

---

### read_file(path) — capability: filesystem.read

- IN: file path string
- DOES: calls Filesystem MCP server tool `read_text_file` via mcp_client adapter
- OUT: dict with success, result (file contents), error
- ROLE: Execute (tool) — bridges capability to MCP
- FAIL: MCP server not connected → error; MCP call fails → error from adapter

---

## Request Flow (MCP Pipeline)

```
1. Decision chooses capability     → e.g. "web.search"
2. Constraint checks if allowed    → allowed=true, approval=inform
3. Executor calls execute_tool()   → resolves "web.search" to bridge function
4. Bridge calls mcp.call_tool()    → "exa", "web_search_exa", {"query": "..."}
5. MCP client sends JSON-RPC       → stdio transport to Exa subprocess
6. Exa MCP server processes        → calls Exa API, returns content blocks
7. MCP client normalizes response  → extracts text, checks isError
8. Bridge returns dict             → {success, result, error}
9. Executor wraps in ExecutionResult
```

## What Changed From Local Stubs

- Removed: calculator.py, file_reader.py, web_search.py (local stubs)
- Added: mcp_web_search.py, mcp_filesystem.py (MCP bridges)
- Capability names unchanged: web.search, filesystem.read
- Executor unchanged: still calls execute_tool(capability, args)
- MCP details hidden behind bridge + adapter layers
