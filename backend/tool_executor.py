"""
Tool Executor — runs concrete tool calls and captures results.

Responsibilities:
    - resolve capability → tool function via the router
    - execute the tool with provided arguments
    - capture result, errors, and metadata
    - enforce retry limits from system rules
    - never fabricate results

The executor does not decide policy.
It only runs what the pipeline has approved.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from rules import SystemRules, default_rules
from tool_router import resolve

logger = logging.getLogger(__name__)


_BRIDGE_KEYS = frozenset({"success", "result", "error"})


def _unwrap_bridge_result(result: Any) -> Any:
    """If the tool returned only the standard MCP bridge keys, expose inner `result` to callers.

    Avoids double-wrapping so TOOL mode and agent_loop pass real strings/lists to the LLM.
    Tools that add extra keys (e.g. count, events) keep the full dict.
    """
    if not isinstance(result, dict) or result.get("success") is not True:
        return result
    if not frozenset(result.keys()) <= _BRIDGE_KEYS:
        return result
    return result.get("result")


def _is_non_retryable_mcp_error(message: str) -> bool:
    """True when the MCP/tool layer reported a failure that won't fix itself on retry."""
    m = message.lower()
    needles = (
        "eisdir",
        "enoent",
        "eacces",
        "eperm",
        "enotdir",
        "einval",
        "no such file",
        "path not found",
        "file exists",
        "already exists",
        "is a directory",
        "not a directory",
        "permission denied",
        "invalid argument",
        # Exa / search: retrying the same query does not help
        "no search results",
        "no results found",
    )
    return any(n in m for n in needles)


def _extract_inner_error(result: Any) -> str | None:
    """Check for MCP-level errors hidden inside a successful wrapper response.

    Some tool functions return {"success": False, "error": "..."} from the
    MCP server even though the Python function itself didn't throw.
    This catches that case so we can retry or report properly.
    """
    if not isinstance(result, dict):
        return None
    if "success" in result and not result["success"]:
        return result.get("error", "unknown MCP error")
    inner = result.get("result")
    if isinstance(inner, dict) and "success" in inner and not inner["success"]:
        return inner.get("error", "unknown inner MCP error")
    return None


async def execute_tool(
    capability: str,
    args: dict[str, Any] | None = None,
    *,
    rules: SystemRules = default_rules,
) -> dict[str, Any]:
    """
    Execute a single tool call.

    Returns a dict with keys:
        success  — bool
        result   — tool output (or None on failure)
        error    — error message (or None on success)
        attempts — how many tries it took
        elapsed  — wall-clock seconds
    """
    tool_fn = resolve(capability)
    if tool_fn is None:
        return {
            "success": False,
            "result": None,
            "error": f"No tool registered for capability '{capability}'",
            "attempts": 0,
            "elapsed": 0.0,
        }

    args = args or {}
    last_error: str | None = None
    attempts_used = 0

    for attempt in range(1, rules.max_tool_retries + 1):
        attempts_used = attempt
        t0 = time.monotonic()
        try:
            result = await tool_fn(**args)
            elapsed = time.monotonic() - t0

            inner_error = _extract_inner_error(result)
            if inner_error:
                logger.warning(
                    "Tool '%s' wrapper succeeded but MCP inner error on attempt %d: %s",
                    capability, attempt, inner_error,
                )
                last_error = inner_error
                if _is_non_retryable_mcp_error(inner_error):
                    break
                continue

            logger.info(
                "Tool '%s' succeeded on attempt %d (%.2fs)",
                capability, attempt, elapsed,
            )
            return {
                "success": True,
                "result": _unwrap_bridge_result(result),
                "error": None,
                "attempts": attempt,
                "elapsed": elapsed,
            }
        except ValueError as exc:
            last_error = str(exc)
            logger.warning(
                "Tool '%s' non-retryable ValueError: %s",
                capability, last_error,
            )
            break
        except Exception as exc:
            last_error = str(exc)
            logger.warning(
                "Tool '%s' attempt %d failed: %s",
                capability, attempt, last_error,
            )
            if _is_non_retryable_mcp_error(last_error):
                break

    return {
        "success": False,
        "result": None,
        "error": f"Tool '{capability}' failed after {attempts_used} attempts: {last_error}",
        "attempts": attempts_used,
        "elapsed": 0.0,
    }
