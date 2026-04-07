"""
MCP Client Adapter — connects to MCP servers and calls tools.

This module abstracts MCP transport details so the rest of the backend
thinks in capabilities, not MCP protocol specifics.

Flow:
    capability → bridge module → mcp_client.call_tool() → MCP server → normalized dict

The adapter manages persistent connections across the app lifecycle:
    startup  → connect_stdio() / connect_sse() for each server
    request  → call_tool() on already-connected session
    shutdown → disconnect_all()
"""

from __future__ import annotations

import logging
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

logger = logging.getLogger(__name__)


@dataclass
class MCPServerInfo:
    """Metadata about a connected MCP server."""
    name: str
    transport: str
    session: ClientSession


class MCPClient:
    """Manages connections to one or more MCP servers.

    Usage:
        client = MCPClient()
        await client.connect_stdio("exa", command="npx", args=["-y", "exa-mcp-server"], env={...})
        result = await client.call_tool("exa", "web_search_exa", {"query": "hello"})
        await client.disconnect_all()
    """

    def __init__(self) -> None:
        self._servers: dict[str, MCPServerInfo] = {}
        self._exit_stack = AsyncExitStack()

    async def connect_stdio(
        self,
        name: str,
        *,
        command: str,
        args: list[str],
        env: dict[str, str] | None = None,
    ) -> None:
        """Connect to an MCP server over stdio (spawns a subprocess)."""
        params = StdioServerParameters(command=command, args=args, env=env)

        read, write = await self._exit_stack.enter_async_context(
            stdio_client(params)
        )
        session = await self._exit_stack.enter_async_context(
            ClientSession(read, write)
        )
        await session.initialize()

        self._servers[name] = MCPServerInfo(
            name=name, transport="stdio", session=session,
        )

        tools = await session.list_tools()
        tool_names = [t.name for t in tools.tools]
        logger.info("MCP connected: %s (stdio) — tools: %s", name, tool_names)

    async def call_tool(
        self,
        server_name: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        """Call a tool on a connected MCP server.

        Returns a normalized dict:
            success  — bool
            result   — extracted text content (or None)
            error    — error message (or None)
            raw      — original MCP content blocks for debugging
        """
        info = self._servers.get(server_name)
        if info is None:
            return {
                "success": False,
                "result": None,
                "error": f"MCP server '{server_name}' is not connected",
                "raw": None,
            }

        try:
            mcp_result = await info.session.call_tool(tool_name, arguments=arguments)

            text_parts = []
            for block in mcp_result.content:
                if hasattr(block, "text"):
                    text_parts.append(block.text)

            combined = "\n".join(text_parts) if text_parts else ""

            if mcp_result.isError:
                return {
                    "success": False,
                    "result": None,
                    "error": combined or "MCP tool returned an error",
                    "raw": mcp_result.content,
                }

            return {
                "success": True,
                "result": combined,
                "error": None,
                "raw": mcp_result.content,
            }

        except Exception as exc:
            logger.exception("MCP call_tool failed: %s/%s", server_name, tool_name)
            return {
                "success": False,
                "result": None,
                "error": str(exc),
                "raw": None,
            }

    def is_connected(self, server_name: str) -> bool:
        return server_name in self._servers

    def connected_servers(self) -> list[str]:
        return list(self._servers)

    async def disconnect_all(self) -> None:
        """Shut down all MCP server connections."""
        await self._exit_stack.aclose()
        self._servers.clear()
        logger.info("All MCP connections closed")


# Module-level singleton — bridges import this to call tools.
mcp = MCPClient()
