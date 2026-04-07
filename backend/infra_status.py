"""Read-only infrastructure status for the Tools panel (MCP, local LLM, Discord bridge)."""

from __future__ import annotations

import logging
import subprocess
from typing import Any

import httpx

from mcp_client import mcp
from policy_loader import PolicyLLM

logger = logging.getLogger(__name__)


def _ollama_bases_from_policy() -> list[str]:
    bases: set[str] = set()
    for url in (
        PolicyLLM.classifier_base_url,
        PolicyLLM.memory_base_url,
        PolicyLLM.llm_base_url,
    ):
        if not url:
            continue
        u = url.strip()
        if "localhost" not in u and "127.0.0.1" not in u:
            continue
        base = u.rstrip("/")
        if base.endswith("/v1"):
            base = base[:-3].rstrip("/")
        bases.add(base)
    return sorted(bases)


async def local_llm_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for base in _ollama_bases_from_policy():
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(f"{base}/api/tags", timeout=3.0)
                ok = r.status_code == 200
                models: list[str] = []
                if ok:
                    models = [
                        str(m.get("name", ""))
                        for m in r.json().get("models", [])
                        if m.get("name")
                    ][:24]
                rows.append({"base": base, "ok": ok, "models": models})
        except Exception as e:
            logger.debug("local LLM probe failed %s: %s", base, e)
            rows.append({"base": base, "ok": False, "models": []})
    return rows


def discord_bridge_running() -> bool:
    """Best-effort: True if the Discord bridge bot process is running (Linux/macOS pgrep).

    Matches typical launches:
    - ``python …/discord-bridge/bot.py`` (literal ``discord-bridge/bot.py`` in argv)
    - ``cd discord-bridge && .venv/bin/python bot.py`` (argv has ``discord-bridge`` in the
      Python path and ``bot.py`` separately — the substring ``discord-bridge/bot.py`` never
      appeared contiguously, so a naive pgrep stayed false while Discord worked).
    """
    pattern = r"discord-bridge.*\bbot\.py(\s|$)"
    try:
        r = subprocess.run(
            ["pgrep", "-f", pattern],
            capture_output=True,
            timeout=2.0,
        )
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False


async def collect_infra_status() -> dict[str, Any]:
    from infra_launch import process_control_allowed

    return {
        "ap": "ok",
        "mcp_connected": mcp.connected_servers(),
        "local_llm": await local_llm_rows(),
        "discord_bridge": {
            "running": discord_bridge_running(),
            "detection": "pgrep -f ERE: discord-bridge.*\\bbot.py",
            "start_available": process_control_allowed(),
        },
    }
