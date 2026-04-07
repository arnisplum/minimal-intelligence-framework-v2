"""Tests for computer.use DashScope multimodal path."""

from __future__ import annotations

import base64
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_dashscope_vision_path_uses_multimodal_chat():
    from tools import computer_use as cu

    fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40

    async def fake_capture(_monitor: int) -> str:
        return base64.b64encode(fake_png).decode()

    mock_resp = MagicMock()
    mock_resp.choices = [MagicMock()]
    mock_resp.choices[0].message.content = "I see a terminal window."

    mock_client = MagicMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_resp)

    with (
        patch.object(cu, "active_provider_uses_dashscope", return_value=True),
        patch.object(cu, "_take_screenshot_monitor", side_effect=fake_capture),
        patch.object(cu, "get_client", return_value=mock_client),
    ):
        out = await cu.computer_use(task="what is on screen")

    assert out["success"] is True
    assert "terminal" in (out["result"] or "").lower()
    mock_client.chat.completions.create.assert_awaited_once()
    call_kw = mock_client.chat.completions.create.await_args.kwargs
    assert "messages" in call_kw
    assert call_kw["model"]  # from policy
    user_msg = call_kw["messages"][0]
    parts = user_msg["content"]
    assert any(p.get("type") == "image_url" for p in parts)
    img = next(p for p in parts if p.get("type") == "image_url")
    assert "data:image/png;base64," in img["image_url"]["url"]


def test_parse_monitor():
    from tools.computer_use import _parse_monitor

    assert _parse_monitor(None, 0) == 0
    assert _parse_monitor(2, 0) == 2
    assert _parse_monitor("1", 0) == 1
    assert _parse_monitor("nope", 3) == 3


def test_active_provider_uses_dashscope_under_scope(monkeypatch):
    from config import settings
    from llm_client import active_provider_uses_dashscope, llm_provider_scope
    from schemas import TaskRequest

    monkeypatch.setattr(settings, "dashscope_api_key", "sk-test")
    req = TaskRequest(user_input="hi", session_id="s", llm_provider="qwen36")
    with llm_provider_scope(req):
        assert active_provider_uses_dashscope() is True
    assert active_provider_uses_dashscope() is False
