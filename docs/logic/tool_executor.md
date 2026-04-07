# tool_executor.py — Tool Runner

File: `backend/tool_executor.py`

---

### execute_tool(capability, args, rules)

- IN: capability name, argument dict, system rules (for retry limit)
- DOES: resolves capability to a tool function via the router (now an MCP bridge function); calls it with the provided args; retries up to max_tool_retries on failure; captures timing and error info
- OUT: dict with success, result, error, attempts, elapsed
- ROLE: Execute (runs the approved tool call — MCP-agnostic)
- FAIL: no tool registered → immediate failure with error message; all retries exhausted → returns last error
