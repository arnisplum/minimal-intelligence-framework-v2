"""
Local Agent tools — host-side helpers (not MCP servers).

Register tool handlers by importing ``repo_tools`` (side effect: ``@register_tool``).
``main.py`` loads this via ``importlib.import_module("local_agent_tools")`` at the end of ``_register_tools()``.
"""

from __future__ import annotations

from local_agent_tools import repo_tools as _repo_tools  # noqa: F401
