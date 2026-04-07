"""
System Memory Storage — environment scan and capabilities.

Detects OS, hardware, runtime, tools, models, and derives capabilities.
Lightweight: uses platform, shutil, and minimal subprocess calls.
Updates incrementally.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any

from memory.mem_config import SYSTEM_ROOT
from memory.storage.base import read_json, read_md, write_json, write_md

logger = logging.getLogger(__name__)


def _run(cmd: list[str], fallback: str = "unknown") -> str:
    try:
        return subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=5).strip()
    except Exception:
        return fallback


def _scan_identity() -> dict[str, str]:
    return {
        "machine_name": platform.node(),
        "user_name": os.environ.get("USER", os.environ.get("USERNAME", "unknown")),
        "environment_type": "local",
        "system_role": "AP personal AI backend",
    }


def _scan_hardware() -> dict[str, Any]:
    cpu_count = os.cpu_count() or 0
    try:
        import psutil
        ram_gb = round(psutil.virtual_memory().total / (1024 ** 3), 1)
    except ImportError:
        ram_total = _run(["free", "-b"], "0")
        try:
            ram_gb = round(int(ram_total.splitlines()[1].split()[1]) / (1024 ** 3), 1)
        except Exception:
            ram_gb = 0

    gpu = _run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader,nounits"], "none")

    return {
        "cpu": platform.processor() or _run(["uname", "-p"]),
        "cpu_cores": cpu_count,
        "ram_gb": ram_gb,
        "gpu": gpu if gpu != "none" else None,
        "storage": _run(["df", "-h", "--output=size,avail", "/"], "unknown"),
    }


def _scan_os() -> dict[str, str]:
    return {
        "os_name": platform.system(),
        "version": platform.version(),
        "release": platform.release(),
        "architecture": platform.machine(),
    }


def _scan_runtime() -> dict[str, Any]:
    return {
        "python_version": platform.python_version(),
        "python_path": shutil.which("python3") or shutil.which("python") or "not found",
        "node_version": _run(["node", "--version"]),
        "pip_packages": _run(["pip", "list", "--format=columns"], "unavailable")[:500],
    }


def _scan_tools() -> dict[str, str | None]:
    tools_to_check = [
        "git", "docker", "ffmpeg", "curl", "wget", "gcc", "make",
        "npm", "npx", "cargo", "go",
    ]
    found = {}
    for tool in tools_to_check:
        path = shutil.which(tool)
        if path:
            found[tool] = _run([tool, "--version"])[:80]
    return found


def _scan_models() -> dict[str, Any]:
    models: dict[str, Any] = {"external_apis": ["openai"]}
    ollama_path = shutil.which("ollama")
    if ollama_path:
        raw = _run(["ollama", "list"])
        models["local_ollama"] = raw[:500] if raw != "unknown" else None
    return models


def _scan_environment() -> dict[str, Any]:
    return {
        "home": str(os.path.expanduser("~")),
        "shell": os.environ.get("SHELL", "unknown"),
        "important_paths": {
            "home": str(os.path.expanduser("~")),
            "documents": str(os.path.expanduser("~/Documents")),
        },
    }


def _derive_capabilities(hw: dict, tools: dict, models: dict, runtime: dict) -> dict[str, bool]:
    return {
        "can_run_python": bool(shutil.which("python3") or shutil.which("python")),
        "has_gpu": hw.get("gpu") is not None,
        "can_run_local_llm": "local_ollama" in models and models["local_ollama"] is not None,
        "can_access_filesystem": True,
        "can_execute_terminal": True,
        "has_docker": "docker" in tools,
        "has_git": "git" in tools,
        "has_node": bool(shutil.which("node")),
    }


def run_scan() -> None:
    """Run a full system scan and write results to ~/.ap/memory/system/."""
    logger.info("Running system scan...")

    identity = _scan_identity()
    hardware = _scan_hardware()
    os_info = _scan_os()
    runtime = _scan_runtime()
    tools = _scan_tools()
    models = _scan_models()
    environment = _scan_environment()
    capabilities = _derive_capabilities(hardware, tools, models, runtime)

    identity_md = f"""# System Identity
- Machine: {identity['machine_name']}
- User: {identity['user_name']}
- Environment: {identity['environment_type']}
- Role: {identity['system_role']}
"""
    write_md(SYSTEM_ROOT / "identity.md", identity_md)
    write_json(SYSTEM_ROOT / "hardware.json", hardware)
    write_json(SYSTEM_ROOT / "os.json", os_info)
    write_json(SYSTEM_ROOT / "runtime.json", runtime)
    write_json(SYSTEM_ROOT / "tools.json", tools)
    write_json(SYSTEM_ROOT / "models.json", models)
    write_json(SYSTEM_ROOT / "environment.json", environment)
    write_json(SYSTEM_ROOT / "capabilities.json", capabilities)

    now = datetime.now(timezone.utc).isoformat()
    scan_entry = f"\n## Scan — {now}\nFull scan completed.\n"
    history_path = SYSTEM_ROOT / "scan_history.md"
    if not history_path.exists():
        write_md(history_path, f"# System Scan History\n{scan_entry}")
    else:
        from memory.storage.base import append_md
        append_md(history_path, scan_entry)

    logger.info("System scan complete — %d capabilities derived", len(capabilities))


# Readers

def get_capabilities() -> dict[str, bool]:
    data = read_json(SYSTEM_ROOT / "capabilities.json")
    return data if isinstance(data, dict) else {}


def get_identity() -> str:
    return read_md(SYSTEM_ROOT / "identity.md")


def get_tools() -> dict[str, Any]:
    data = read_json(SYSTEM_ROOT / "tools.json")
    return data if isinstance(data, dict) else {}


def get_models() -> dict[str, Any]:
    data = read_json(SYSTEM_ROOT / "models.json")
    return data if isinstance(data, dict) else {}


def get_runtime() -> dict[str, Any]:
    data = read_json(SYSTEM_ROOT / "runtime.json")
    return data if isinstance(data, dict) else {}


def is_scan_done() -> bool:
    return (SYSTEM_ROOT / "capabilities.json").exists()


def get_hardware() -> dict[str, Any]:
    data = read_json(SYSTEM_ROOT / "hardware.json")
    return data if isinstance(data, dict) else {}


def get_os_snapshot() -> dict[str, Any]:
    data = read_json(SYSTEM_ROOT / "os.json")
    return data if isinstance(data, dict) else {}


def get_environment_snapshot() -> dict[str, Any]:
    data = read_json(SYSTEM_ROOT / "environment.json")
    return data if isinstance(data, dict) else {}


def build_runtime_context_detail(max_chars: int) -> str:
    """Compact markdown-ish text from last system scan for retrieval M."""
    if not is_scan_done():
        return (
            "System scan not available yet. Data is written to ~/.ap/memory/system/ "
            "after the first backend startup."
        )
    chunks: list[str] = []
    ident = get_identity().strip()
    if ident:
        chunks.append(ident[:1400])

    hw = get_hardware()
    if hw:
        chunks.append("Hardware (JSON): " + json.dumps(hw, default=str, separators=(",", ":")))

    osn = get_os_snapshot()
    if osn:
        chunks.append("OS (JSON): " + json.dumps(osn, default=str, separators=(",", ":")))

    env = get_environment_snapshot()
    if env:
        chunks.append("Environment (JSON): " + json.dumps(env, default=str, separators=(",", ":"))[:500])

    tools = get_tools()
    if tools:
        names = sorted(tools.keys())
        chunks.append("Detected CLI tools: " + ", ".join(names))
        for name in names[:12]:
            ver = tools.get(name)
            if ver and str(ver) != "unknown":
                chunks.append(f"  - {name}: {str(ver)[:100]}")

    caps = get_capabilities()
    if caps:
        chunks.append("Derived capability flags (JSON): " + json.dumps(caps, separators=(",", ":")))

    models = get_models()
    if models:
        chunks.append("Models (JSON): " + json.dumps(models, default=str, separators=(",", ":"))[:700])

    text = "\n".join(chunks)
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3] + "..."


def build_runtime_line(code_root: str, vault_path: str | None) -> str:
    """Single line for every-request M anchor."""
    scan = "scan=ok" if is_scan_done() else "scan=pending"
    vault = f"vault={vault_path}" if vault_path else "vault=not_configured"
    return f"AP code root: {code_root} | {scan} | {vault}"
