# main.py — API Entry Point

File: `backend/main.py`

---

### lifespan(_app)

- IN: FastAPI app instance
- DOES: configures logging, auto-imports tool bridge modules (triggering @register_tool decorators), connects MCP servers, logs capabilities and connected servers; on shutdown disconnects all MCP servers
- OUT: nothing (startup/shutdown side effects)
- ROLE: initializes the system before any request, tears down MCP on exit
- FAIL: MCP connection failures are logged but don't block startup — bridges will return errors on use

---

### _register_tools()

- IN: nothing
- DOES: auto-imports every module in tools/ package so bridge decorators fire
- OUT: nothing
- ROLE: populates the capability registry
- FAIL: import error → startup fails

---

### _connect_mcp_servers()

- IN: nothing (reads from settings)
- DOES: connects Exa MCP if EXA_API_KEY is set; connects Filesystem MCP if FILESYSTEM_MCP_ALLOWED_DIRS is set; passes environment and args from config
- OUT: nothing (MCP sessions stored in mcp singleton)
- ROLE: startup — brings MCP servers online
- FAIL: missing key/dirs → warning logged, server skipped; connection error → exception logged, server skipped

---

### process_request(request) [POST /process]

- IN: TaskRequest from HTTP body
- DOES: passes request to brain.process, returns the full pipeline trace
- OUT: PipelineTrace (every layer visible)
- ROLE: full-transparency API endpoint
- FAIL: pipeline errors propagate as HTTP 500

---

### ask(request) [POST /ask]

- IN: TaskRequest from HTTP body
- DOES: runs full pipeline, returns only the execution result
- OUT: ExecutionResult (final answer only)
- ROLE: convenience endpoint hiding pipeline internals
- FAIL: same as /process

---

### health() [GET /health]

- IN: nothing
- DOES: returns ok
- OUT: {"status": "ok"}
- ROLE: liveness check
- FAIL: cannot fail

---

### capabilities() [GET /capabilities]

- IN: nothing
- DOES: returns list of registered capability families
- OUT: {"available": [...]}
- ROLE: inspection endpoint
- FAIL: returns empty list if no tools registered
