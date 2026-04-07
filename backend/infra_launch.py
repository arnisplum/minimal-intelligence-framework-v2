"""Opt-in spawning of helper processes (e.g. Discord bridge) from the Tools UI.

⚠️ Only active when AP_ALLOW_PROCESS_CONTROL is set (local dev convenience).
Never expose arbitrary shell commands.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from memory.mem_config import ap_repo_root

logger = logging.getLogger(__name__)


def process_control_allowed() -> bool:
    v = os.environ.get("AP_ALLOW_PROCESS_CONTROL", "").strip().lower()
    return v in ("1", "true", "yes", "on")


def _discord_bridge_dir() -> Path:
    return ap_repo_root() / "discord-bridge"


def _python_for_bridge(bridge: Path) -> Path:
    if sys.platform == "win32":
        venv_py = bridge / ".venv" / "Scripts" / "python.exe"
    else:
        venv_py = bridge / ".venv" / "bin" / "python"
    if venv_py.is_file():
        return venv_py
    return Path(sys.executable)


def start_discord_bridge() -> dict:
    """Spawn discord-bridge/bot.py in the background if allowed and not already running."""
    from infra_status import discord_bridge_running

    if not process_control_allowed():
        return {
            "success": False,
            "error": "process_control_disabled",
            "message": (
                "Set environment variable AP_ALLOW_PROCESS_CONTROL=1 and restart "
                "the AP backend to enable starting the bridge from the UI."
            ),
        }

    if discord_bridge_running():
        return {
            "success": True,
            "already_running": True,
            "message": "Discord bridge is already running.",
        }

    bridge = _discord_bridge_dir()
    bot = bridge / "bot.py"
    if not bot.is_file():
        return {
            "success": False,
            "error": "bot_missing",
            "message": f"Expected {bot} — is this the AP repo root?",
        }

    py = _python_for_bridge(bridge)
    log_path = bridge / "bridge_ui_launch.log"
    try:
        log_f = open(log_path, "a", encoding="utf-8", buffering=1)
        log_f.write(f"\n--- UI launch {datetime.now(timezone.utc).isoformat()} ---\n")
    except OSError as e:
        return {
            "success": False,
            "error": "log_open_failed",
            "message": str(e),
        }

    try:
        if sys.platform == "win32":
            proc = subprocess.Popen(  # noqa: S603
                [str(py), str(bot)],
                cwd=str(bridge),
                stdout=log_f,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,  # type: ignore[attr-defined]
            )
        else:
            proc = subprocess.Popen(  # noqa: S603
                [str(py), str(bot)],
                cwd=str(bridge),
                stdout=log_f,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
    except OSError as e:
        log_f.close()
        logger.exception("Discord bridge Popen failed")
        return {
            "success": False,
            "error": "spawn_failed",
            "message": str(e),
        }

    logger.info("Discord bridge started from UI (pid=%s, log=%s)", proc.pid, log_path)
    return {
        "success": True,
        "pid": proc.pid,
        "log_file": str(log_path),
        "message": "Discord bridge started. Refresh status in a few seconds.",
    }
