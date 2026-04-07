"""
MCP Bridge: web.search → Exa MCP server (web_search_exa tool).

Registers the same capability name the rest of the system already uses.
Internally routes to the Exa MCP server via the mcp_client adapter.
"""

from __future__ import annotations

import logging
from typing import Any

from mcp_client import mcp
from tool_router import register_tool

logger = logging.getLogger(__name__)

_MCP_SERVER = "exa"
_MCP_TOOL = "web_search_exa"


@register_tool("web.search", primary_arg="query")
async def web_search(query: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Search the web via Exa MCP server."""
    if not mcp.is_connected(_MCP_SERVER):
        logger.warning(
            "web.search skipped — MCP server %r not connected (check EXA_API_KEY and startup logs)",
            _MCP_SERVER,
        )
        return {
            "success": False,
            "result": None,
            "error": f"MCP server '{_MCP_SERVER}' is not connected",
        }

    result = await mcp.call_tool(_MCP_SERVER, _MCP_TOOL, {"query": query})
    if not result["success"]:
        err = result.get("error") or ""
        logger.warning(
            "web.search Exa MCP error (query=%r): %s",
            (query or "")[:200],
            err[:500] if err else "(no message)",
        )

    return {
        "success": result["success"],
        "result": result["result"],
        "error": result["error"],
    }
