"""
Read-only snapshot of the host machine and AP install (from ~/.ap/memory/system scan).
"""

from __future__ import annotations

import json
from typing import Any

from config import settings
from memory.mem_config import ap_repo_root
from memory.storage.system import (
    build_runtime_context_detail,
    build_runtime_line,
    get_capabilities,
    get_environment_snapshot,
    get_hardware,
    get_identity,
    get_models,
    get_os_snapshot,
    get_runtime,
    get_tools,
    is_scan_done,
)
from policy_loader import PolicyObsidian, PolicyRetrieval
from tool_router import register_tool


def _code_root() -> str:
    from pathlib import Path

    raw = (settings.ap_code_root or "").strip()
    if raw:
        return str(Path(raw).expanduser().resolve())
    return str(ap_repo_root().resolve())


@register_tool("system.context", primary_arg="detail")
async def tool_system_context(detail: str = "summary", **_kw: Any) -> dict[str, Any]:
    """Return scan-backed facts: hardware, OS, CLI tools, AP root, vault path.

    detail: \"summary\" (structured JSON string) or \"full\" / \"verbose\" (long text block).
    """
    d = (detail or "summary").strip().lower()
    root = _code_root()
    vault = PolicyObsidian.vault_path()

    if d in ("full", "detail", "verbose"):
        text = build_runtime_context_detail(PolicyRetrieval.runtime_detail_max_chars)
        return {
            "success": True,
            "result": text,
            "ap_code_root": root,
            "obsidian_vault_path": vault,
        }

    if not is_scan_done():
        return {
            "success": True,
            "result": json.dumps(
                {
                    "ap_code_root": root,
                    "obsidian_vault_path": vault,
                    "scan_done": False,
                    "note": "Run backend once to populate ~/.ap/memory/system/",
                },
                indent=2,
            ),
        }

    payload: dict[str, Any] = {
        "ap_code_root": root,
        "runtime_line": build_runtime_line(root, vault),
        "obsidian_vault_path": vault,
        "scan_done": True,
        "identity_markdown": get_identity().strip()[:2000],
        "hardware": get_hardware(),
        "os": get_os_snapshot(),
        "environment": get_environment_snapshot(),
        "tools": get_tools(),
        "capabilities": get_capabilities(),
        "models": get_models(),
        "runtime": get_runtime(),
    }
    body = json.dumps(payload, default=str, indent=2)
    if len(body) > 14_000:
        body = body[:14_000] + "\n…"
    return {"success": True, "result": body}
