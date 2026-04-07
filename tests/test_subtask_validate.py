"""Tests for supervisor subtask pre-flight validation and web worker."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import AsyncMock, patch

from schemas import SubTask
from supervisor.subtask_validate import validate_subtask_args


def _st(
    worker: str,
    worker_args: dict | None = None,
    description: str = "Test step",
) -> SubTask:
    return SubTask(
        id="s1",
        description=description,
        worker=worker,  # type: ignore[arg-type]
        worker_args=worker_args or {},
        done_criteria="done",
    )


def test_browser_without_url_fails():
    assert validate_subtask_args(_st("browser", {"action": "navigate"})) is not None


def test_browser_bad_scheme_fails():
    err = validate_subtask_args(
        _st("browser", {"url": "ftp://x", "action": "navigate"}),
    )
    assert err is not None
    assert "http" in err.lower()


def test_browser_https_passes():
    assert validate_subtask_args(
        _st("browser", {"url": "https://example.com", "action": "navigate"}),
    ) is None


def test_web_query_passes():
    assert validate_subtask_args(
        _st("web", {"query": "Suno API documentation"}),
    ) is None


def test_web_uses_description_when_no_query():
    assert validate_subtask_args(
        _st("web", {}, description="Find YouTube Data API limits"),
    ) is None


def test_web_empty_description_and_query_fails():
    assert validate_subtask_args(_st("web", {}, description="   ")) is not None


@pytest.mark.asyncio
async def test_run_web_calls_web_search():
    from supervisor.workers import _run_web

    captured: dict = {}

    async def fake_execute_tool(cap: str, args: dict):
        captured["cap"] = cap
        captured["args"] = args
        return {"success": True, "result": "search results here"}

    with patch("tool_executor.execute_tool", side_effect=fake_execute_tool):
        st = _st("web", {"query": "test query"})
        out = await _run_web(st, "")

    assert captured["cap"] == "web.search"
    assert captured["args"]["query"] == "test query"
    assert "search results" in out
