# mcp_client.py — MCP Adapter

File: `backend/mcp_client.py`

---

### MCPClient (class)

- ROLE: manages persistent connections to MCP servers; provides a single call_tool() method for all bridges
- LIFECYCLE: startup connects, requests use, shutdown disconnects

---

### mcp.connect_stdio(name, command, args, env)

- IN: server name, shell command to launch the MCP server, arguments, optional environment variables
- DOES: spawns the MCP server as a subprocess, opens stdio transport, initializes the MCP session, lists available tools
- OUT: nothing (stores session internally)
- ROLE: startup — connects one MCP server
- FAIL: logs exception, server stays unconnected (bridges will return an error on call)

---

### mcp.call_tool(server_name, tool_name, arguments)

- IN: which MCP server, which tool on that server, argument dict
- DOES: calls the tool via the MCP session, extracts text from content blocks, checks isError flag
- OUT: normalized dict — success, result (text), error, raw (original content blocks)
- ROLE: the single MCP call point for all bridge modules
- FAIL: server not connected → error dict; MCP call exception → error dict with message

---

### mcp.disconnect_all()

- IN: nothing
- DOES: closes all MCP server connections and subprocess transports
- OUT: nothing
- ROLE: shutdown cleanup
- FAIL: logs and continues

---

### mcp (module singleton)

- The module exports a single `MCPClient` instance
- All bridge modules import `mcp` from here to call tools
- main.py imports `mcp` to manage lifecycle
