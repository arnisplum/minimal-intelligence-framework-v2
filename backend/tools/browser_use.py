"""
Tool Bridge: browser.* capabilities → browser-use library.

browser-use drives Chromium via Playwright and an LLM agent loop.
It reads the DOM/accessibility tree for fast, precise web interaction.

When BROWSER_USE_CDP_URL is set, connects to the user's real Chrome
(launched with --remote-debugging-port=9222) so AP can reuse existing
logins, cookies, and sessions.

Capabilities:
    browser.navigate — open a URL, return page content summary
    browser.extract  — go to a URL, extract specific data
    browser.act      — perform a multi-step interactive web task
"""

from __future__ import annotations

import logging
from typing import Any

from config import settings
from tool_router import register_tool

logger = logging.getLogger(__name__)


async def _bring_browser_to_front(agent: Any) -> None:
    """Activate the automated browser tab via CDP (headed / CDP sessions)."""
    if not settings.browser_use_bring_to_front:
        return
    if settings.browser_use_headless and not (settings.browser_use_cdp_url or "").strip():
        return

    bs = agent.browser_session
    if bs is None:
        return

    try:
        page = await bs.get_current_page()
        if page is None:
            pages = await bs.get_pages()
            page = pages[0] if pages else None
        if page is None:
            logger.debug("browser bring_to_front: no page target yet")
            return
        session_id = await page.session_id
        await bs.cdp_client.send.Page.bringToFront(session_id=session_id)
        logger.info("Browser tab brought to front (CDP Page.bringToFront)")
    except Exception as exc:
        logger.warning("browser bring_to_front failed (non-fatal): %s", exc)


def _build_llm():
    """Build the LLM used by the browser-use agent (separate from AP's decision model)."""
    from browser_use import ChatOpenAI

    return ChatOpenAI(model=settings.browser_use_model)


def _build_browser():
    """Create a Browser instance — real Chrome via CDP or fresh Chromium."""
    from browser_use import Browser

    if settings.browser_use_cdp_url:
        logger.info("Connecting to real Chrome via CDP: %s", settings.browser_use_cdp_url)
        return Browser(cdp_url=settings.browser_use_cdp_url)
    return Browser(headless=settings.browser_use_headless)


async def _run_agent(task: str, max_steps: int = 25) -> dict[str, Any]:
    """Spin up a browser-use Agent, run the task, and return a normalized result.

    A fresh Browser is created per call because browser-use kills the underlying
    Chromium process when the agent finishes. Reusing a stale instance causes
    "CDP client not initialized" errors.
    """
    from browser_use import Agent

    try:
        browser = _build_browser()
        agent = Agent(
            task=task,
            llm=_build_llm(),
            browser=browser,
            max_steps=max_steps,
        )
        bring_once: dict[str, bool] = {"done": False}

        async def _on_step_start(a: Any) -> None:
            if bring_once["done"]:
                return
            bring_once["done"] = True
            await _bring_browser_to_front(a)

        result = await agent.run(max_steps=max_steps, on_step_start=_on_step_start)

        if result.has_errors():
            errors = result.errors() or []
            parts: list[str] = []
            for e in errors[:3]:
                if e is None:
                    parts.append("(unspecified step error)")
                else:
                    msg = str(e).strip()
                    parts.append(msg if msg else repr(e))
            detail = "; ".join(parts) if parts else "no error details"
            return {"success": False, "result": None, "error": f"Browser agent errors: {detail}"}

        final = result.final_result() if hasattr(result, "final_result") else None
        if not final and hasattr(result, "extracted_content"):
            content = result.extracted_content()
            if content:
                final = "\n".join(str(c) for c in content if c)
        if not final and hasattr(result, "model_thoughts"):
            thoughts = result.model_thoughts()
            if thoughts:
                final = thoughts[-1] if thoughts else None
        if not final:
            final = f"Browser task completed in {result.number_of_steps()} steps. No text result extracted."

        return {"success": True, "result": final, "error": None}
    except Exception as exc:
        logger.exception("browser-use agent failed: %s", exc)
        return {"success": False, "result": None, "error": str(exc)}


@register_tool("browser.navigate", primary_arg="url")
async def browser_navigate(url: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Open a URL and return a summary of the page content."""
    if not url:
        return {"success": False, "result": None, "error": "No URL provided"}
    return await _run_agent(
        f"Navigate to {url} and summarize the main content of the page.",
        max_steps=10,
    )


@register_tool("browser.extract", primary_arg="task")
async def browser_extract(task: str = "", url: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Go to a URL and extract specific data."""
    if not task:
        return {"success": False, "result": None, "error": "No extraction task provided"}
    prompt = f"Go to {url} and {task}" if url else task
    return await _run_agent(prompt, max_steps=20)


@register_tool("browser.act", primary_arg="task")
async def browser_act(task: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Perform a multi-step interactive web task (fill forms, click, submit)."""
    if not task:
        return {"success": False, "result": None, "error": "No task provided"}
    return await _run_agent(task, max_steps=30)
