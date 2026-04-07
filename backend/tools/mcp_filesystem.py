"""
MCP Bridge: filesystem capabilities → Filesystem MCP server.

Capabilities:
    filesystem.read   → read_text_file (files) or list_directory (dirs)
    filesystem.write  → write_file
    filesystem.mkdir  → create_directory
    filesystem.delete → remove_file
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

from mcp_client import mcp
from tool_router import register_tool

_MCP_SERVER = "filesystem"


def _combined_error_text(mcp_result: dict[str, Any]) -> str:
    parts = [str(mcp_result.get("error") or ""), str(mcp_result.get("result") or "")]
    return " ".join(parts).lower()


async def _mcp_list_directory(abs_path: str) -> dict[str, Any]:
    """List directory via MCP; same shape as filesystem.read success/failure."""
    result = await mcp.call_tool(_MCP_SERVER, "list_directory", {"path": abs_path})
    if result.get("success") and result.get("result") is not None:
        body = result["result"] or ""
        return {
            "success": True,
            "result": f"(directory: {abs_path})\n\n{body}",
            "error": None,
        }
    return {
        "success": result["success"],
        "result": result["result"],
        "error": result["error"],
    }


def _check_connected() -> dict[str, Any] | None:
    if not mcp.is_connected(_MCP_SERVER):
        return {
            "success": False,
            "result": None,
            "error": f"MCP server '{_MCP_SERVER}' is not connected",
        }
    return None


@register_tool("filesystem.read", primary_arg="path")
async def read_file(path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Read a text file via Filesystem MCP server, or list entries if path is a directory."""
    if err := _check_connected():
        return err
    raw = (path or "").strip()
    if not raw:
        return {"success": False, "result": None, "error": "path is required"}
    abs_path = os.path.realpath(os.path.expanduser(raw))
    if os.path.isdir(abs_path):
        return await _mcp_list_directory(abs_path)

    result = await mcp.call_tool(_MCP_SERVER, "read_text_file", {"path": abs_path})
    if result.get("success"):
        return {
            "success": True,
            "result": result["result"],
            "error": None,
        }
    # Python and Node can disagree (mount timing, symlinks); retry as directory.
    if "eisdir" in _combined_error_text(result):
        logger.info("read_text_file returned EISDIR for %s — listing as directory", abs_path)
        return await _mcp_list_directory(abs_path)
    return {
        "success": result.get("success", False),
        "result": result.get("result"),
        "error": result.get("error"),
    }


@register_tool("filesystem.write", primary_arg="path")
async def write_file(path: str = "", content: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Write content to a file via Filesystem MCP server."""
    if err := _check_connected():
        return err
    result = await mcp.call_tool(_MCP_SERVER, "write_file", {
        "path": path,
        "content": content,
    })
    return {
        "success": result["success"],
        "result": result["result"],
        "error": result["error"],
    }


@register_tool("filesystem.mkdir", primary_arg="path")
async def create_directory(path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Create a directory via Filesystem MCP server."""
    if err := _check_connected():
        return err
    result = await mcp.call_tool(_MCP_SERVER, "create_directory", {"path": path})
    return {
        "success": result["success"],
        "result": result["result"],
        "error": result["error"],
    }


@register_tool("filesystem.delete", primary_arg="path")
async def delete_file(path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Delete a file or empty directory via Filesystem MCP server."""
    if err := _check_connected():
        return err
    result = await mcp.call_tool(_MCP_SERVER, "remove_file", {"path": path})
    return {
        "success": result["success"],
        "result": result["result"],
        "error": result["error"],
    }
