"""
Tool Bridge: computer.use — desktop screenshot + LLM loop.

- Default (OpenAI route): GPT-5.4 Responses API with built-in ``computer`` tool;
  local PIL/mss capture and xdotool actions.

- DashScope route (``llm_provider`` = qwen / qwen36): one multimodal chat
  (screenshot + task) via compatible-mode ``chat.completions`` — no OpenAI
  computer tool or Playwright. Vision-only (describe / answer about the screen);
  no xdotool loop.

Requires: xdotool (OpenAI path), X11, Pillow. Per-monitor capture uses ``mss``.
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import subprocess
from typing import Any

from openai import AsyncOpenAI

from config import settings
from llm_client import active_provider_uses_dashscope, effective_extra_body, get_client
from policy_loader import PolicyLLM
from tool_router import register_tool

logger = logging.getLogger(__name__)

_BUTTON_MAP = {"left": 1, "right": 3, "middle": 2}
_KEY_MAP = {
    "ENTER": "Return", "RETURN": "Return",
    "TAB": "Tab",
    "BACKSPACE": "BackSpace",
    "DELETE": "Delete",
    "ESCAPE": "Escape", "ESC": "Escape",
    "SPACE": "space",
    "CTRL": "ctrl", "CONTROL": "ctrl",
    "ALT": "alt",
    "SHIFT": "shift",
    "META": "super", "SUPER": "super", "WIN": "super",
    "ARROWUP": "Up", "ARROWDOWN": "Down",
    "ARROWLEFT": "Left", "ARROWRIGHT": "Right",
    "PAGEUP": "Prior", "PAGEDOWN": "Next",
    "HOME": "Home", "END": "End",
    "F1": "F1", "F2": "F2", "F3": "F3", "F4": "F4",
    "F5": "F5", "F6": "F6", "F7": "F7", "F8": "F8",
    "F9": "F9", "F10": "F10", "F11": "F11", "F12": "F12",
}


def _take_screenshot_monitor_sync(monitor_index: int) -> str:
    """Capture display and return base64-encoded PNG.

    ``monitor_index`` 0: full virtual desktop (all monitors) via mss when
    available, else PIL ImageGrab. ``monitor_index`` >= 1: single physical
    monitor via mss (1-based in user terms; matches mss.monitors[1], ...).
    """
    from PIL import Image

    w, h = settings.computer_use_display_width, settings.computer_use_display_height

    if monitor_index < 0:
        raise ValueError("monitor must be >= 0")

    img: Any
    if monitor_index == 0:
        try:
            import mss
            with mss.mss() as sct:
                shot = sct.grab(sct.monitors[0])
                img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        except Exception as exc:
            logger.warning("mss full-desktop capture failed (%s), using PIL ImageGrab", exc)
            from PIL import ImageGrab
            img = ImageGrab.grab()
    else:
        import mss
        with mss.mss() as sct:
            if monitor_index >= len(sct.monitors):
                raise ValueError(
                    f"monitor {monitor_index} invalid: use 0..{len(sct.monitors) - 1} "
                    f"({len(sct.monitors) - 1} physical display(s))"
                )
            shot = sct.grab(sct.monitors[monitor_index])
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    if img.size != (w, h):
        img = img.resize((w, h))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


async def _take_screenshot_monitor(monitor_index: int) -> str:
    return await asyncio.to_thread(_take_screenshot_monitor_sync, monitor_index)


async def _take_screenshot() -> str:
    """Alias for OpenAI computer loop: full desktop (monitor 0)."""
    return await _take_screenshot_monitor(0)


def _parse_monitor(raw: Any, default: int) -> int:
    if raw is None:
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


async def _computer_use_dashscope_vision(task: str, monitor: int) -> dict[str, Any]:
    """Single-turn screen description via DashScope multimodal chat."""
    try:
        b64 = await _take_screenshot_monitor(monitor)
    except Exception as exc:
        logger.exception("Desktop capture failed")
        return {
            "success": False,
            "result": None,
            "error": f"Desktop capture failed: {exc}",
        }

    vision_model = PolicyLLM.computer_use_dashscope_vision_model
    client = get_client()
    user_text = (
        "The attached image is a screenshot of the user's desktop "
        f"(capture monitor index {monitor}; 0 = all displays).\n\n"
        f"User request:\n{task}"
    )
    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                },
                {"type": "text", "text": user_text},
            ],
        },
    ]
    extra = effective_extra_body()
    kwargs: dict[str, Any] = {
        "model": vision_model,
        "messages": messages,
        "max_tokens": 4096,
        "temperature": float(PolicyLLM.executor_temperature),
    }
    if extra:
        kwargs["extra_body"] = extra

    try:
        resp = await client.chat.completions.create(**kwargs)
    except Exception as exc:
        logger.exception("DashScope vision chat failed")
        return {
            "success": False,
            "result": None,
            "error": f"Vision model request failed: {exc}",
        }

    choice = resp.choices[0].message
    text = (choice.content or "").strip()
    if not text:
        return {
            "success": False,
            "result": None,
            "error": "Vision model returned empty content",
        }
    note = (
        f"[DashScope vision path: model={vision_model}, monitor={monitor}. "
        "Mouse/keyboard control requires OpenAI computer.use route.]\n\n"
    )
    return {"success": True, "result": note + text, "error": None}


def _xdo(*args: str) -> subprocess.CompletedProcess:
    """Run an xdotool command synchronously."""
    return subprocess.run(["xdotool", *args], capture_output=True, text=True, timeout=10)


def _normalize_key(key: str) -> str:
    """Map OpenAI key names to xdotool key names."""
    return _KEY_MAP.get(key.upper(), key)


async def _execute_action(action: dict[str, Any]) -> None:
    """Execute a single GPT-5.4 computer action via xdotool."""
    action_type = action.get("type", "")

    try:
        if action_type == "click":
            x, y = int(action["x"]), int(action["y"])
            btn = _BUTTON_MAP.get(action.get("button", "left"), 1)
            await asyncio.to_thread(_xdo, "mousemove", "--sync", str(x), str(y))
            await asyncio.to_thread(_xdo, "click", str(btn))

        elif action_type == "double_click":
            x, y = int(action["x"]), int(action["y"])
            btn = _BUTTON_MAP.get(action.get("button", "left"), 1)
            await asyncio.to_thread(_xdo, "mousemove", "--sync", str(x), str(y))
            await asyncio.to_thread(_xdo, "click", "--repeat", "2", str(btn))

        elif action_type == "type":
            text = action.get("text", "")
            if text:
                await asyncio.to_thread(_xdo, "type", "--delay", "12", "--", text)

        elif action_type == "keypress":
            keys = action.get("keys", [])
            if keys:
                combo = "+".join(_normalize_key(k) for k in keys)
                await asyncio.to_thread(_xdo, "key", combo)

        elif action_type == "scroll":
            x = int(action.get("x", 0))
            y = int(action.get("y", 0))
            dy = int(action.get("scroll_y", 0))
            dx = int(action.get("scroll_x", 0))
            await asyncio.to_thread(_xdo, "mousemove", "--sync", str(x), str(y))
            for _ in range(abs(dy)):
                await asyncio.to_thread(_xdo, "click", "5" if dy > 0 else "4")
            for _ in range(abs(dx)):
                await asyncio.to_thread(_xdo, "click", "7" if dx > 0 else "6")

        elif action_type == "drag":
            path = action.get("path", [])
            if len(path) >= 2:
                start = path[0]
                await asyncio.to_thread(
                    _xdo, "mousemove", "--sync",
                    str(int(start["x"])), str(int(start["y"])),
                )
                await asyncio.to_thread(_xdo, "mousedown", "1")
                for point in path[1:]:
                    await asyncio.to_thread(
                        _xdo, "mousemove", "--sync",
                        str(int(point["x"])), str(int(point["y"])),
                    )
                await asyncio.to_thread(_xdo, "mouseup", "1")

        elif action_type == "move":
            x, y = int(action["x"]), int(action["y"])
            await asyncio.to_thread(_xdo, "mousemove", "--sync", str(x), str(y))

        elif action_type == "wait":
            ms = int(action.get("ms", 1000))
            await asyncio.sleep(ms / 1000)

        elif action_type == "screenshot":
            pass  # handled in the main loop

        else:
            logger.warning("Unknown action type: %s", action_type)

    except Exception as exc:
        logger.warning("Action %s failed: %s", action_type, exc)


@register_tool("computer.use", primary_arg="task")
async def computer_use(task: str = "", **kwargs: Any) -> dict[str, Any]:
    """Desktop: OpenAI computer loop, or DashScope one-shot vision when on qwen routes."""
    if not task:
        return {"success": False, "result": None, "error": "No task provided"}

    if not settings.computer_use_enabled:
        return {
            "success": False, "result": None,
            "error": "Computer use is disabled in configuration",
        }

    monitor = _parse_monitor(
        kwargs.get("monitor"), PolicyLLM.computer_use_default_monitor,
    )

    if active_provider_uses_dashscope():
        return await _computer_use_dashscope_vision(task, monitor)

    oai = AsyncOpenAI(api_key=settings.openai_api_key)
    max_steps = settings.computer_use_max_steps
    tools = [{"type": "computer"}]

    response = await oai.responses.create(
        model="gpt-5.4",
        tools=tools,
        input=task,
    )

    for step in range(max_steps):
        logger.info("Computer use step %d/%d", step + 1, max_steps)

        computer_call = None
        final_text = None

        for item in response.output:
            if item.type == "computer_call":
                computer_call = item
            elif item.type == "message":
                parts = []
                if hasattr(item, "content") and item.content:
                    for c in item.content:
                        if hasattr(c, "text"):
                            parts.append(c.text)
                if parts:
                    final_text = "\n".join(parts)

        if not computer_call:
            return {
                "success": True,
                "result": final_text or "Task completed — no further actions needed.",
                "error": None,
            }

        actions = computer_call.actions or []

        needs_screenshot = False
        for action in actions:
            atype = action.get("type", "") if isinstance(action, dict) else getattr(action, "type", "")
            raw = action if isinstance(action, dict) else action.model_dump() if hasattr(action, "model_dump") else {}
            if atype == "screenshot":
                needs_screenshot = True
            else:
                await _execute_action(raw)
                await asyncio.sleep(0.15)

        if needs_screenshot or True:
            await asyncio.sleep(0.4)
            b64 = await _take_screenshot()

        response = await oai.responses.create(
            model="gpt-5.4",
            tools=tools,
            previous_response_id=response.id,
            input=[{
                "type": "computer_call_output",
                "call_id": computer_call.call_id,
                "output": {
                    "type": "computer_screenshot",
                    "image_url": f"data:image/png;base64,{b64}",
                },
            }],
        )

    return {
        "success": True,
        "result": f"Computer use reached the step limit ({max_steps}). The task may be incomplete.",
        "error": None,
    }
