"""
Tool Router — maps capability families to concrete tool implementations.

Flow:  Need → Capability → Tool → Script → Result

AI thinks in capabilities ("web.search"), not raw script names.
The router resolves that abstract need to a concrete callable.

Each tool declares:
    - its callable implementation
    - the name of its primary input parameter
This avoids keyword-based arg routing in the executor (Rule 3).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)

ToolFunction = Callable[..., Awaitable[dict[str, Any]]]


@dataclass
class ToolEntry:
    """A registered tool: its callable + the name of its primary input param."""
    fn: ToolFunction
    primary_arg: str


_REGISTRY: dict[str, ToolEntry] = {}


def register_tool(
    capability: str,
    *,
    primary_arg: str = "input",
) -> Callable[[ToolFunction], ToolFunction]:
    """Decorator that registers a tool function under a capability family.

    Args:
        capability:  The capability family name (e.g. "web.search").
        primary_arg: The parameter name the tool expects for the user's
                     primary input (declared by the tool, not guessed).
    """
    def decorator(fn: ToolFunction) -> ToolFunction:
        _REGISTRY[capability] = ToolEntry(fn=fn, primary_arg=primary_arg)
        logger.info(
            "Registered tool: %s → %s (primary_arg=%s)",
            capability, fn.__name__, primary_arg,
        )
        return fn
    return decorator


def resolve(capability: str) -> ToolFunction | None:
    """Look up the concrete callable for a capability family."""
    entry = _REGISTRY.get(capability)
    return entry.fn if entry else None


def resolve_primary_arg(capability: str) -> str:
    """Return the declared primary-input parameter name for a capability.

    Falls back to "input" if the capability is unknown — this is safe
    because the tool executor will pass it as a kwarg and the tool
    can ignore unexpected names.
    """
    entry = _REGISTRY.get(capability)
    return entry.primary_arg if entry else "input"


def available_capabilities() -> list[str]:
    """Return all capability families that have registered tools."""
    return list(_REGISTRY)


def load_registry_metadata(path: str | Path = "tool_registry.json") -> list[dict[str, Any]]:
    """Load the declarative tool registry (metadata only, for inspection)."""
    p = Path(path)
    if not p.exists():
        return []
    with p.open() as f:
        return json.load(f)


_registry_cache: list[dict[str, Any]] | None = None


def openai_tool_schemas(
    filter_capabilities: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Generate OpenAI function-calling tool definitions from the registry.

    Returns a list of dicts in the format expected by the OpenAI
    ``tools`` parameter::

        [{"type": "function", "function": {"name": ..., "description": ..., "parameters": ...}}]

    Only tools that are both *enabled* in tool_registry.json AND have a
    registered callable in _REGISTRY are included.  An optional
    *filter_capabilities* list further restricts the output.
    """
    global _registry_cache
    if _registry_cache is None:
        _registry_cache = load_registry_metadata()

    schemas: list[dict[str, Any]] = []
    for entry in _registry_cache:
        cap = entry.get("capability", "")
        if not entry.get("enabled", False):
            continue
        if cap not in _REGISTRY:
            continue
        if filter_capabilities is not None and cap not in filter_capabilities:
            continue

        params = entry.get("parameters", {
            "type": "object",
            "properties": {entry.get("primary_arg", "input"): {"type": "string"}},
            "required": [entry.get("primary_arg", "input")],
        })

        schemas.append({
            "type": "function",
            "function": {
                "name": cap,
                "description": entry.get("description", ""),
                "parameters": params,
            },
        })

    return schemas
