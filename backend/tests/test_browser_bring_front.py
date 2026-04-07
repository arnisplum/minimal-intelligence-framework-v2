"""Tests for browser-use CDP bring-to-front hook."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tools import browser_use as bu


class _FakePage:
    @property
    async def session_id(self) -> str:
        return "sid-1"


@pytest.mark.asyncio
async def test_bring_browser_to_front_calls_cdp():
    agent = MagicMock()
    bs = MagicMock()
    bs.get_current_page = AsyncMock(return_value=_FakePage())
    bs.cdp_client = MagicMock()
    bs.cdp_client.send.Page.bringToFront = AsyncMock()
    agent.browser_session = bs

    with patch.object(bu.settings, "browser_use_bring_to_front", True):
        with patch.object(bu.settings, "browser_use_headless", False):
            await bu._bring_browser_to_front(agent)

    bs.cdp_client.send.Page.bringToFront.assert_awaited_once_with(session_id="sid-1")


@pytest.mark.asyncio
async def test_bring_skipped_when_disabled():
    agent = MagicMock()
    bs = MagicMock()
    bs.get_current_page = AsyncMock(return_value=_FakePage())
    bs.cdp_client = MagicMock()
    bs.cdp_client.send.Page.bringToFront = AsyncMock()
    agent.browser_session = bs

    with patch.object(bu.settings, "browser_use_bring_to_front", False):
        await bu._bring_browser_to_front(agent)

    bs.cdp_client.send.Page.bringToFront.assert_not_awaited()


@pytest.mark.asyncio
async def test_bring_falls_back_to_first_page():
    agent = MagicMock()
    bs = MagicMock()
    bs.get_current_page = AsyncMock(return_value=None)
    bs.get_pages = AsyncMock(return_value=[_FakePage()])
    bs.cdp_client = MagicMock()
    bs.cdp_client.send.Page.bringToFront = AsyncMock()
    agent.browser_session = bs

    with patch.object(bu.settings, "browser_use_bring_to_front", True):
        with patch.object(bu.settings, "browser_use_headless", False):
            await bu._bring_browser_to_front(agent)

    bs.cdp_client.send.Page.bringToFront.assert_awaited_once_with(session_id="sid-1")
