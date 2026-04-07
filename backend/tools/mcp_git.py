"""
MCP Bridge: git capabilities → Git MCP server (mcp-server-git).

Capabilities:
    git.status       → git_status
    git.log          → git_log
    git.diff         → git_diff
    git.diff_staged  → git_diff_staged
    git.diff_unstaged→ git_diff_unstaged
    git.show         → git_show
    git.branch       → git_branch
    git.add          → git_add
    git.commit       → git_commit
    git.create_branch→ git_create_branch
    git.checkout     → git_checkout
    git.reset        → git_reset
"""

from __future__ import annotations

from typing import Any

from mcp_client import mcp
from tool_router import register_tool

_MCP_SERVER = "git"


def _check_connected() -> dict[str, Any] | None:
    if not mcp.is_connected(_MCP_SERVER):
        return {
            "success": False,
            "result": None,
            "error": f"MCP server '{_MCP_SERVER}' is not connected",
        }
    return None


def _ok(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "success": result["success"],
        "result": result["result"],
        "error": result["error"],
    }


# ---------------------------------------------------------------------------
# Read-only capabilities
# ---------------------------------------------------------------------------

@register_tool("git.status", primary_arg="repo_path")
async def git_status(repo_path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Show working tree status of a git repository."""
    if err := _check_connected():
        return err
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_status", {"repo_path": repo_path}))


@register_tool("git.log", primary_arg="repo_path")
async def git_log(
    repo_path: str = "",
    max_count: int = 10,
    **_kwargs: Any,
) -> dict[str, Any]:
    """Show commit log for a git repository."""
    if err := _check_connected():
        return err
    args: dict[str, Any] = {"repo_path": repo_path, "max_count": max_count}
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_log", args))


@register_tool("git.diff", primary_arg="repo_path")
async def git_diff(
    repo_path: str = "",
    target: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    """Show differences between branches, commits, or working tree."""
    if err := _check_connected():
        return err
    args: dict[str, Any] = {"repo_path": repo_path}
    if target:
        args["target"] = target
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_diff", args))


@register_tool("git.diff_staged", primary_arg="repo_path")
async def git_diff_staged(repo_path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Show changes staged for the next commit."""
    if err := _check_connected():
        return err
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_diff_staged", {"repo_path": repo_path}))


@register_tool("git.diff_unstaged", primary_arg="repo_path")
async def git_diff_unstaged(repo_path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Show changes in the working directory not yet staged."""
    if err := _check_connected():
        return err
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_diff_unstaged", {"repo_path": repo_path}))


@register_tool("git.show", primary_arg="repo_path")
async def git_show(
    repo_path: str = "",
    revision: str = "HEAD",
    **_kwargs: Any,
) -> dict[str, Any]:
    """Show the contents of a specific commit."""
    if err := _check_connected():
        return err
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_show", {
        "repo_path": repo_path,
        "revision": revision,
    }))


@register_tool("git.branch", primary_arg="repo_path")
async def git_branch(repo_path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """List branches in a git repository."""
    if err := _check_connected():
        return err
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_branch", {"repo_path": repo_path}))


# ---------------------------------------------------------------------------
# Write capabilities (require approval via policy.json)
# ---------------------------------------------------------------------------

@register_tool("git.add", primary_arg="repo_path")
async def git_add(
    repo_path: str = "",
    files: list[str] | None = None,
    **_kwargs: Any,
) -> dict[str, Any]:
    """Stage file contents for the next commit."""
    if err := _check_connected():
        return err
    args: dict[str, Any] = {"repo_path": repo_path}
    if files:
        args["files"] = files
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_add", args))


@register_tool("git.commit", primary_arg="repo_path")
async def git_commit(
    repo_path: str = "",
    message: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    """Record changes to the repository."""
    if err := _check_connected():
        return err
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_commit", {
        "repo_path": repo_path,
        "message": message,
    }))


@register_tool("git.create_branch", primary_arg="repo_path")
async def git_create_branch(
    repo_path: str = "",
    branch_name: str = "",
    base_branch: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    """Create a new branch, optionally from a base branch."""
    if err := _check_connected():
        return err
    args: dict[str, Any] = {"repo_path": repo_path, "branch_name": branch_name}
    if base_branch:
        args["base_branch"] = base_branch
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_create_branch", args))


@register_tool("git.checkout", primary_arg="repo_path")
async def git_checkout(
    repo_path: str = "",
    branch_name: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    """Switch branches in a git repository."""
    if err := _check_connected():
        return err
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_checkout", {
        "repo_path": repo_path,
        "branch_name": branch_name,
    }))


@register_tool("git.reset", primary_arg="repo_path")
async def git_reset(repo_path: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Unstage all staged changes."""
    if err := _check_connected():
        return err
    return _ok(await mcp.call_tool(_MCP_SERVER, "git_reset", {"repo_path": repo_path}))
