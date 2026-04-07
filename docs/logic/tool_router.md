# tool_router.py — Capability Router

File: `backend/tool_router.py`

---

### register_tool(capability, primary_arg) [decorator]

- IN: capability family name (e.g. "web.search"), primary input parameter name
- DOES: registers a tool function in the global registry under the given capability, storing both the callable and its primary_arg
- OUT: the decorated function (unchanged)
- ROLE: populates A (available actions) at import time
- FAIL: overwrites silently if same capability registered twice

---

### resolve(capability)

- IN: capability family name
- DOES: looks up the registered callable for that capability
- OUT: tool function or None
- ROLE: Execute uses this to find the tool to run
- FAIL: unknown capability → None

---

### resolve_primary_arg(capability)

- IN: capability family name
- DOES: looks up the declared primary input parameter name for the tool
- OUT: parameter name string (defaults to "input" if unknown)
- ROLE: Execute uses this to build tool arguments without keyword matching
- FAIL: unknown capability → "input"

---

### available_capabilities()

- IN: nothing
- DOES: returns all registered capability family names
- OUT: list of strings
- ROLE: exposed via /capabilities API endpoint
- FAIL: returns empty list if nothing registered

---

### load_registry_metadata(path)

- IN: path to tool_registry.json
- DOES: loads declarative tool metadata for inspection
- OUT: list of metadata dicts
- ROLE: informational only — not used for routing
- FAIL: file missing → empty list
