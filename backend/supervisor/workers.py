"""
Workers — concrete executors for supervisor subtasks.

Each worker takes a SubTask, runs it, and returns a result string.
Workers are stateless — all context comes from the subtask itself.

Available workers:
    llm        — reasoning, synthesis, code generation
    filesystem — read/write files via MCP
    terminal   — sandboxed shell commands
    browser    — web navigation and extraction (navigate / extract only)
    web        — web search via Exa (web.search)
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from schemas import SubTask

logger = logging.getLogger(__name__)

_TERMINAL_DENYLIST = frozenset({
    "shutdown", "reboot", "poweroff", "halt", "init",
    "mkfs", "fdisk", "parted", "dd",
    "passwd", "useradd", "userdel", "usermod", "groupadd",
    "chown", "chgrp",
    "mount", "umount",
    "iptables", "ip6tables", "nft", "ufw",
    "systemctl", "service",
    "crontab",
    "su",
    "nc", "ncat", "socat",
})

_TERMINAL_DANGEROUS_PATTERNS = (
    "rm -rf /",
    "rm -rf /*",
    "rm -rf ~",
    ":(){ :|:& };:",
    "> /dev/sd",
    "mkfs.",
    "dd if=",
    "chmod -r 777 /",
    "$(curl",
    "`curl",
    "bash <(curl",
    "bash <(wget",
    "| bash -c",
    "| sh -c",
)

_PIPE_SHELL_TARGETS = frozenset({"sh", "bash", "zsh", "dash"})


def _check_terminal_safety(command: str) -> None:
    """Block dangerous commands. Allow everything else — timeout is the safety net."""
    cmd_lower = command.lower().strip()

    for pattern in _TERMINAL_DANGEROUS_PATTERNS:
        if pattern in cmd_lower:
            raise PermissionError(f"Command matches dangerous pattern: '{pattern}'")

    if "|" in cmd_lower:
        for segment in cmd_lower.split("|"):
            target = segment.strip().split()[0].split("/")[-1] if segment.strip() else ""
            if target in _PIPE_SHELL_TARGETS:
                raise PermissionError(
                    f"Piping to shell interpreter '{target}' is blocked for safety"
                )

    tokens = cmd_lower.split()
    first_token = tokens[0].split("/")[-1] if tokens else ""

    if first_token == "sudo":
        first_token = tokens[1].split("/")[-1] if len(tokens) > 1 else "sudo"

    if first_token in _TERMINAL_DENYLIST:
        raise PermissionError(
            f"Command '{first_token}' is in the terminal denylist. "
            f"Blocked: {sorted(_TERMINAL_DENYLIST)}"
        )


async def execute_subtask(subtask: SubTask, plan_context: str = "") -> str:
    """
    Dispatch a subtask to the appropriate worker.

    Returns the result string. Raises on unrecoverable errors.
    """
    dispatch = {
        "llm": _run_llm,
        "filesystem": _run_filesystem,
        "terminal": _run_terminal,
        "browser": _run_browser,
        "web": _run_web,
    }

    handler = dispatch.get(subtask.worker)
    if not handler:
        raise ValueError(f"Unknown worker type: {subtask.worker}")

    return await handler(subtask, plan_context)


# ---------------------------------------------------------------------------
# LLM Worker
# ---------------------------------------------------------------------------

async def _run_llm(subtask: SubTask, plan_context: str) -> str:
    """Use GPT for reasoning, synthesis, or code generation."""
    from llm_client import effective_decision_model, get_client
    from policy_loader import PolicyPrompts

    client = get_client()
    model_id = effective_decision_model()
    prompt = subtask.worker_args.get("prompt", subtask.description)

    messages: list[dict[str, str]] = [
        {"role": "system", "content": PolicyPrompts.identity},
        {"role": "system", "content": PolicyPrompts.rules},
        {"role": "system", "content": (
            f"{PolicyPrompts.executor_ops}\n\n"
            "You are executing a specific subtask within a larger plan. "
            "Focus only on this subtask. Be precise and complete."
        )},
    ]
    if plan_context:
        messages.append({"role": "system", "content": f"Plan context:\n{plan_context}"})
    messages.append({"role": "user", "content": prompt})

    response = await client.chat.completions.create(
        model=model_id,
        temperature=0.3,
        messages=messages,
    )
    return response.choices[0].message.content or ""


# ---------------------------------------------------------------------------
# Filesystem Worker
# ---------------------------------------------------------------------------

def _check_mcp_result(result: dict, capability: str) -> str:
    """Check both the tool_executor wrapper and the inner MCP result.

    tool_executor returns {"success": True, "result": <inner>} when the function
    call itself didn't throw. But the inner result may contain its own
    {"success": False, "error": "..."} from the MCP server.
    """
    if not result["success"]:
        raise RuntimeError(f"{capability} failed: {result['error']}")
    inner = result.get("result")
    if isinstance(inner, dict) and "success" in inner and not inner["success"]:
        raise RuntimeError(f"{capability} failed: {inner.get('error', 'unknown MCP error')}")
    return str(inner) if inner is not None else ""


async def _run_filesystem(subtask: SubTask, plan_context: str) -> str:
    """Read or write files via the existing MCP tool executor."""
    from tool_executor import execute_tool

    args = subtask.worker_args
    action = args.get("action", "read")
    path = args.get("path", "")

    if not path:
        raise ValueError("filesystem worker requires 'path' in worker_args")

    if action == "read":
        result = await execute_tool("filesystem.read", {"path": path})
        try:
            return _check_mcp_result(result, "filesystem.read")
        except RuntimeError:
            return f"Path does not exist or is not readable: {path}"

    if action == "write":
        content = args.get("content", "")
        if not content and plan_context:
            content = plan_context

        import os
        parent = os.path.dirname(path)
        if parent and not os.path.exists(parent):
            mkdir_result = await execute_tool("filesystem.mkdir", {"path": parent})
            _check_mcp_result(mkdir_result, "filesystem.mkdir")

        result = await execute_tool("filesystem.write", {
            "path": path,
            "content": content,
        })
        _check_mcp_result(result, "filesystem.write")
        return f"Written to {path} ({len(content)} chars)"

    if action == "list":
        result = await execute_tool("filesystem.read", {"path": path})
        try:
            return _check_mcp_result(result, "filesystem.list")
        except RuntimeError:
            return f"Directory does not exist yet: {path}"

    raise ValueError(f"Unknown filesystem action: {action}")


# ---------------------------------------------------------------------------
# Terminal Worker
# ---------------------------------------------------------------------------

async def _run_terminal(subtask: SubTask, plan_context: str) -> str:
    """Run a sandboxed shell command."""
    from policy_loader import PolicySupervisor

    args = subtask.worker_args
    command = args.get("command", "")
    working_dir = args.get("working_dir", None)
    timeout = min(
        args.get("timeout", PolicySupervisor.terminal_timeout),
        PolicySupervisor.terminal_timeout,
    )

    if not command:
        raise ValueError("terminal worker requires 'command' in worker_args")

    _check_terminal_safety(command)

    logger.info("Terminal exec: %s (timeout=%ds)", command[:80], timeout)

    proc = await asyncio.create_subprocess_shell(
        command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=working_dir,
    )

    try:
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(), timeout=timeout,
        )
    except asyncio.TimeoutError:
        proc.kill()
        raise RuntimeError(f"Command timed out after {timeout}s: {command[:80]}")

    output_parts = []
    if stdout:
        output_parts.append(stdout.decode(errors="replace"))
    if stderr:
        output_parts.append(f"[stderr]\n{stderr.decode(errors='replace')}")

    output = "\n".join(output_parts) or "(no output)"

    if proc.returncode != 0:
        raise RuntimeError(
            f"Command exited with code {proc.returncode}: {command[:80]}\n{output[:2000]}"
        )

    return output[:4000]


# ---------------------------------------------------------------------------
# Web Worker (Exa search)
# ---------------------------------------------------------------------------

async def _run_web(subtask: SubTask, plan_context: str) -> str:
    """Run a web search via web.search (Exa MCP)."""
    from tool_executor import execute_tool

    args = subtask.worker_args
    query = (args.get("query") or "").strip() or (subtask.description or "").strip()
    if not query:
        raise ValueError("web worker requires 'query' in worker_args or a non-empty description")

    result = await execute_tool("web.search", {"query": query})
    if result["success"]:
        return str(result["result"] or "")[:4000]
    raise RuntimeError(f"web.search failed: {result.get('error', 'unknown error')}")


# ---------------------------------------------------------------------------
# Browser Worker
# ---------------------------------------------------------------------------

async def _run_browser(subtask: SubTask, plan_context: str) -> str:
    """Web navigation and extraction via existing browser tools."""
    from tool_executor import execute_tool

    args = subtask.worker_args
    action = args.get("action", "navigate")
    url = args.get("url", "")

    if not url:
        raise ValueError("browser worker requires 'url' in worker_args")

    if action == "navigate":
        result = await execute_tool("browser.navigate", {"url": url})
        if result["success"]:
            return str(result["result"])[:4000]
        raise RuntimeError(f"browser.navigate failed: {result['error']}")

    if action == "extract":
        task = args.get("task") or args.get("prompt") or "Extract the main content from this page"
        result = await execute_tool("browser.extract", {
            "url": url,
            "task": task,
        })
        if result["success"]:
            return str(result["result"])[:4000]
        raise RuntimeError(f"browser.extract failed: {result['error']}")

    raise ValueError(f"Unknown browser action: {action}")
