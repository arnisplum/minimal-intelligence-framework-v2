"""
MCP Bridge: video.runway.* → runway-api-mcp-server tools (dev.runwayml.com).

Upstream tool names and schemas: github.com/runwayml/runway-api-mcp-server (src/index.ts).
"""

from __future__ import annotations

import logging
from typing import Any

from mcp_client import mcp
from tool_router import register_tool

logger = logging.getLogger(__name__)

_MCP_SERVER = "runway"


def _not_connected() -> dict[str, Any]:
    return {
        "success": False,
        "result": None,
        "error": (
            f"MCP server '{_MCP_SERVER}' is not connected "
            "(set RUNWAY_MCP_ENABLED=true and RUNWAYML_API_SECRET; see docs/AP update/runway-api-mcp.md)"
        ),
    }


async def _call(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = await mcp.call_tool(_MCP_SERVER, tool, arguments)
    if not result["success"]:
        err = (result.get("error") or "")[:500]
        logger.warning("Runway MCP %s failed: %s", tool, err or "(no message)")
    return {
        "success": result["success"],
        "result": result["result"],
        "error": result["error"],
    }


@register_tool("video.runway.generate", primary_arg="promptImage")
async def video_runway_generate(
    prompt_image: str = "",
    promptImage: str = "",
    prompt_text: str = "",
    promptText: str = "",
    ratio: str = "1280:720",
    duration: int = 5,
    **_kwargs: Any,
) -> dict[str, Any]:
    """Image-to-video via Runway (gen4_turbo). Requires image URL or data URI."""
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()

    img = (promptImage or prompt_image or "").strip()
    if not img:
        return {
            "success": False,
            "result": None,
            "error": "promptImage is required (URL or data URI of the source image)",
        }
    text = (promptText or prompt_text or "").strip() or None
    try:
        dur = 10 if int(duration) == 10 else 5
    except (TypeError, ValueError):
        dur = 5

    args: dict[str, Any] = {
        "promptImage": img,
        "ratio": ratio or "1280:720",
        "duration": dur,
    }
    if text:
        args["promptText"] = text

    return await _call("runway_generateVideo", args)


@register_tool("video.runway.image", primary_arg="promptText")
async def video_runway_image(
    prompt_text: str = "",
    promptText: str = "",
    ratio: str = "1920:1080",
    reference_images: list[dict[str, Any]] | None = None,
    referenceImages: list[dict[str, Any]] | None = None,
    **_kwargs: Any,
) -> dict[str, Any]:
    """Text-to-image via Runway (gen4_image)."""
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()

    pt = (promptText or prompt_text or "").strip()
    if not pt:
        return {
            "success": False,
            "result": None,
            "error": "promptText is required",
        }

    refs = referenceImages if referenceImages is not None else reference_images
    args: dict[str, Any] = {
        "promptText": pt,
        "ratio": ratio or "1920:1080",
    }
    if refs:
        args["referenceImages"] = refs

    return await _call("runway_generateImage", args)


@register_tool("video.runway.upscale", primary_arg="videoUri")
async def video_runway_upscale(
    video_uri: str = "",
    videoUri: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()

    uri = (videoUri or video_uri or "").strip()
    if not uri:
        return {
            "success": False,
            "result": None,
            "error": "videoUri is required",
        }
    return await _call("runway_upscaleVideo", {"videoUri": uri})


@register_tool("video.runway.edit", primary_arg="promptText")
async def video_runway_edit(
    prompt_text: str = "",
    promptText: str = "",
    video_uri: str = "",
    videoUri: str = "",
    ratio: str = "1280:720",
    reference_images: list[dict[str, Any]] | None = None,
    referenceImages: list[dict[str, Any]] | None = None,
    **_kwargs: Any,
) -> dict[str, Any]:
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()

    pt = (promptText or prompt_text or "").strip()
    uri = (videoUri or video_uri or "").strip()
    if not pt or not uri:
        return {
            "success": False,
            "result": None,
            "error": "promptText and videoUri are required",
        }
    refs = referenceImages if referenceImages is not None else reference_images
    args: dict[str, Any] = {
        "promptText": pt,
        "videoUri": uri,
        "ratio": ratio or "1280:720",
    }
    if refs:
        args["referenceImages"] = refs

    return await _call("runway_editVideo", args)


@register_tool("video.runway.task_status", primary_arg="taskId")
async def video_runway_task_status(
    task_id: str = "",
    taskId: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()

    tid = (taskId or task_id or "").strip()
    if not tid:
        return {
            "success": False,
            "result": None,
            "error": "taskId is required",
        }
    return await _call("runway_getTask", {"taskId": tid})


@register_tool("video.runway.task_cancel", primary_arg="taskId")
async def video_runway_task_cancel(
    task_id: str = "",
    taskId: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()

    tid = (taskId or task_id or "").strip()
    if not tid:
        return {
            "success": False,
            "result": None,
            "error": "taskId is required",
        }
    return await _call("runway_cancelTask", {"taskId": tid})


@register_tool("video.runway.org", primary_arg="task")
async def video_runway_org(task: str = "", **_kwargs: Any) -> dict[str, Any]:
    """Organization info and credit balance (upstream: runway_getOrg)."""
    if not mcp.is_connected(_MCP_SERVER):
        return _not_connected()
    _ = task  # optional user text; MCP tool takes no arguments
    return await _call("runway_getOrg", {})
