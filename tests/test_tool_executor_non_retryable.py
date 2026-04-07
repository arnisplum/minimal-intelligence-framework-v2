"""Non-retryable tool failures should not loop max_tool_retries times."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest

import tool_executor
from tool_executor import execute_tool
from rules import SystemRules


@pytest.mark.asyncio
async def test_valueerror_single_attempt():
    async def boom(**_kwargs):
        raise ValueError("bad argument")

    rules = SystemRules(max_tool_retries=5)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tool_executor, "resolve", lambda _c: boom)
        out = await execute_tool("fake.cap", {}, rules=rules)

    assert out["success"] is False
    assert out["attempts"] == 1
    assert "bad argument" in (out["error"] or "")


@pytest.mark.asyncio
async def test_inner_mcp_no_search_results_single_attempt():
    calls = {"n": 0}

    async def returns_no_results(**_kwargs):
        calls["n"] += 1
        return {"success": False, "error": "Error: No search results found"}

    rules = SystemRules(max_tool_retries=5)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tool_executor, "resolve", lambda _c: returns_no_results)
        out = await execute_tool("web.search", {"query": "x"}, rules=rules)

    assert out["success"] is False
    assert calls["n"] == 1
    assert out["attempts"] == 1


@pytest.mark.asyncio
async def test_inner_mcp_eisdir_no_extra_retries():
    calls = {"n": 0}

    async def returns_inner_error(**_kwargs):
        calls["n"] += 1
        return {"success": False, "error": "EISDIR: path is a directory"}

    rules = SystemRules(max_tool_retries=5)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tool_executor, "resolve", lambda _c: returns_inner_error)
        out = await execute_tool("filesystem.write", {"path": "/x"}, rules=rules)

    assert out["success"] is False
    assert calls["n"] == 1
    assert out["attempts"] == 1
