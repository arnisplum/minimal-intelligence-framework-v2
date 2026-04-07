"""
MCP Bridge: google.gmail.search → workspace-mcp tool search_gmail_messages.

Tool name and args match workspace-mcp v1.17+ (see gmail/gmail_tools.py in that package).
"""

from __future__ import annotations

import logging
from typing import Any

from config import settings
from mcp_client import mcp
from tool_router import register_tool

logger = logging.getLogger(__name__)

_MCP_SERVER = "google_workspace"
_MCP_TOOL = "search_gmail_messages"


@register_tool("google.gmail.search", primary_arg="query")
async def google_gmail_search(
    query: str = "",
    user_google_email: str = "",
    page_size: int = 10,
    page_token: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    """Search Gmail via Google Workspace MCP (read-only)."""
    if not mcp.is_connected(_MCP_SERVER):
        logger.warning(
            "google.gmail.search skipped — MCP server %r not connected "
            "(enable GOOGLE_WORKSPACE_MCP_ENABLED and OAuth; see docs/AP update/google-workspace-mcp.md)",
            _MCP_SERVER,
        )
        return {
            "success": False,
            "result": None,
            "error": f"MCP server '{_MCP_SERVER}' is not connected",
        }

    email = (user_google_email or settings.google_workspace_default_email or "").strip()
    if not email:
        return {
            "success": False,
            "result": None,
            "error": (
                "user_google_email is required (or set GOOGLE_WORKSPACE_DEFAULT_EMAIL in backend/.env)"
            ),
        }

    args: dict[str, Any] = {
        "query": query,
        "user_google_email": email,
        "page_size": max(1, min(int(page_size), 100)),
    }
    if page_token and page_token.strip():
        args["page_token"] = page_token.strip()

    result = await mcp.call_tool(_MCP_SERVER, _MCP_TOOL, args)
    if not result["success"]:
        err = result.get("error") or ""
        logger.warning(
            "google.gmail.search MCP error (query=%r): %s",
            (query or "")[:200],
            err[:500] if err else "(no message)",
        )

    return {
        "success": result["success"],
        "result": result["result"],
        "error": result["error"],
    }
