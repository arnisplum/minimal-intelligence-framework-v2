"""
MCP Bridge: code.* capabilities → Tree-sitter MCP server.

Startup sequence (handled by main.py):
    1. connect_stdio("treesitter", ...)
    2. configure(config_path=treesitter_config.yaml)  — sets exclusions
    3. register_project(path, name)                    — registers codebase

Path handling:
    Tree-sitter resolves file_path relative to CWD, not the registered
    project root. To avoid breakage (especially with spaces in project
    paths), all paths are resolved to absolute before being sent to MCP.
    This is centralized in _resolve_path().

Working capabilities (v0.5.1 / tree-sitter 0.25.2):
    code.analyze   — get_ast (single file) or analyze_project (whole project)
    code.read      — get_file (read source with optional line range)
    code.metadata  — get_file_metadata (language, size, lines)

Broken capabilities (NOT registered — see docs/tree-sitter-integration.md):
    get_symbols    — crashes: 'tree_sitter.Query' has no attribute 'captures'
    find_text      — functional but too slow on large projects (scans everything)
    find_usage     — same tree_sitter.Query API breakage as get_symbols
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from mcp_client import mcp
from tool_router import register_tool

logger = logging.getLogger(__name__)

_MCP_SERVER = "treesitter"
_PROJECT_NAME = "ap"
_PROJECT_ROOT: str = ""


# ---------------------------------------------------------------------------
# Startup helpers (called from main.py)
# ---------------------------------------------------------------------------

async def configure(config_path: str) -> bool:
    """Load a YAML config into the tree-sitter server (sets exclusions etc.)."""
    if not mcp.is_connected(_MCP_SERVER):
        return False

    abs_config = str(Path(config_path).resolve())
    result = await mcp.call_tool(
        _MCP_SERVER, "configure", {"config_path": abs_config},
    )
    if result["success"]:
        logger.info("Tree-sitter configured from %s", abs_config)
    else:
        logger.error("Tree-sitter configure failed: %s", result["error"])
    return result["success"]


async def register_project(path: str, name: str | None = None) -> bool:
    """Register a project directory for code analysis."""
    global _PROJECT_ROOT

    if not mcp.is_connected(_MCP_SERVER):
        logger.warning("Tree-sitter MCP not connected — skipping project registration")
        return False

    proj_name = name or _PROJECT_NAME
    abs_path = str(Path(path).resolve())

    result = await mcp.call_tool(
        _MCP_SERVER,
        "register_project_tool",
        {"path": abs_path, "name": proj_name},
    )
    if result["success"]:
        _PROJECT_ROOT = abs_path
        logger.info("Tree-sitter project registered: %s → %s", proj_name, abs_path)
    else:
        logger.error("Tree-sitter project registration failed: %s", result["error"])
    return result["success"]


# ---------------------------------------------------------------------------
# Path adapter — single place where relative→absolute conversion happens
# ---------------------------------------------------------------------------

def _resolve_path(relative_or_absolute: str) -> str:
    """Convert a user-supplied path to absolute, anchored at _PROJECT_ROOT.

    Rules:
        - Already absolute → return as-is
        - Relative          → join with _PROJECT_ROOT
        - Empty             → return empty (caller decides what that means)
    """
    if not relative_or_absolute:
        return ""
    if os.path.isabs(relative_or_absolute):
        return relative_or_absolute
    return os.path.join(_PROJECT_ROOT, relative_or_absolute)


def _not_connected() -> dict[str, Any]:
    return {
        "success": False,
        "result": None,
        "error": f"MCP server '{_MCP_SERVER}' is not connected",
    }


# ---------------------------------------------------------------------------
# Smart path resolution — intercept fuzzy paths before MCP
# ---------------------------------------------------------------------------

def _smart_resolve(path: str) -> str | dict[str, Any]:
    """Try fuzzy resolution, then fall back to literal path.

    Returns a resolved relative path (str) on success,
    or an error dict if the path is ambiguous with multiple candidates.
    """
    if not path:
        return path

    from code_awareness import resolve_file_path
    resolution = resolve_file_path(path)

    if resolution["resolved"]:
        resolved = resolution["resolved"]
        if resolved != path:
            logger.debug("Path resolved: '%s' → '%s'", path, resolved)
        return resolved

    if resolution["candidates"]:
        return {
            "success": False,
            "result": None,
            "error": (
                f"Ambiguous path '{path}'. Did you mean one of:\n"
                + "\n".join(f"  - {c}" for c in resolution["candidates"][:8])
            ),
        }

    return path


# ---------------------------------------------------------------------------
# Registered capabilities
# ---------------------------------------------------------------------------

@register_tool("code.analyze", primary_arg="path")
async def analyze_code(path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Get the AST of a source file, or analyze whole project structure.

    path=""  → analyze_project (high-level structure overview)
    path set → get_ast for that specific file
    """
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()

    if not path:
        result = await mcp.call_tool(
            _MCP_SERVER, "analyze_project",
            {"project": _PROJECT_NAME, "scan_depth": 2},
        )
    else:
        resolved = _smart_resolve(path)
        if isinstance(resolved, dict):
            return resolved
        result = await mcp.call_tool(
            _MCP_SERVER, "get_ast",
            {
                "project": _PROJECT_NAME,
                "path": _resolve_path(resolved),
                "max_depth": 3,
                "include_text": False,
            },
        )

    return {"success": result["success"], "result": result["result"], "error": result["error"]}


@register_tool("code.read", primary_arg="path")
async def read_code(path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Read a source file via tree-sitter, with filesystem.read fallback."""
    resolved_path = path

    if mcp.is_connected(_MCP_SERVER):
        resolved = _smart_resolve(path)
        if isinstance(resolved, dict):
            return resolved
        resolved_path = resolved

        args: dict[str, Any] = {
            "project": _PROJECT_NAME,
            "path": _resolve_path(resolved_path),
        }
        if _kwargs.get("max_lines"):
            args["max_lines"] = _kwargs["max_lines"]
        if _kwargs.get("start_line"):
            args["start_line"] = _kwargs["start_line"]

        result = await mcp.call_tool(_MCP_SERVER, "get_file", args)
        if result["success"]:
            return {"success": True, "result": result["result"], "error": None}
        logger.warning(
            "Tree-sitter get_file failed for '%s': %s — trying filesystem.read",
            path, result.get("error"),
        )

    abs_path = _resolve_path(resolved_path)
    if mcp.is_connected("filesystem"):
        from tool_executor import execute_tool

        fs_wrapped = await execute_tool("filesystem.read", {"path": abs_path})
        if fs_wrapped["success"]:
            return {
                "success": True,
                "result": fs_wrapped["result"],
                "error": None,
            }
        return {
            "success": False,
            "result": None,
            "error": fs_wrapped.get("error", "filesystem read failed"),
        }

    return _not_connected()


@register_tool("code.metadata", primary_arg="path")
async def file_metadata(path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Get metadata for a source file (language, size, line count)."""
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()

    resolved = _smart_resolve(path)
    if isinstance(resolved, dict):
        return resolved

    result = await mcp.call_tool(
        _MCP_SERVER, "get_file_metadata",
        {"project": _PROJECT_NAME, "path": _resolve_path(resolved)},
    )
    return {"success": result["success"], "result": result["result"], "error": result["error"]}
