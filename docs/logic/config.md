# config.py — Environment Config

File: `backend/config.py`

---

### Settings (class)

- IN: environment variables or .env file
- DOES: loads secrets and MCP transport config from environment:
  - `openai_api_key` — for decision and executor LLM calls
  - `log_level` — logging verbosity
  - `exa_api_key` — for Exa MCP web search
  - `exa_mcp_command`, `exa_mcp_args` — how to launch the Exa MCP subprocess
  - `filesystem_mcp_command`, `filesystem_mcp_args` — how to launch the Filesystem MCP subprocess
  - `filesystem_mcp_allowed_dirs` — comma-separated directories the filesystem server may access
- OUT: settings singleton used across the backend
- ROLE: environment-specific secrets and MCP transport config (governance defaults still live in policy.json)
- FAIL: missing .env → uses empty defaults (API calls and MCP connections will fail without keys/dirs)
