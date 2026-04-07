#!/usr/bin/env python3
"""Smoke test for Tier-1 local repo tools (refresh → snapshot → subsystem overview).

Run from repo root or backend:

  cd backend && .venv/bin/python scripts/smoke_repo_tools.py

Optional:
  AP_CODE_INDEX_ROOT=/tmp/ap-code-test .venv/bin/python scripts/smoke_repo_tools.py
  .venv/bin/python scripts/smoke_repo_tools.py --max-metadata 0   # skip metadata samples in refresh
  .venv/bin/python scripts/smoke_repo_tools.py --skip-subsystem     # avoid code.metadata spam if MCP treesitter is down

Requires the same imports as the API (cwd should be ``backend/`` for .env).
``code.subsystem_overview`` calls ``code.metadata`` per key file unless skipped.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import logging
import os
import pkgutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def _text_from_execute(tr: dict) -> tuple[bool, str]:
    """Flatten execute_tool envelope + tool dict {success, result, error}."""
    if not tr.get("success"):
        return False, str(tr.get("error") or "execute_tool failed")
    inner = tr.get("result")
    if isinstance(inner, dict) and "success" in inner:
        if inner.get("success"):
            r = inner.get("result")
            body = r if isinstance(r, str) else str(r)
            return True, body
        return False, str(inner.get("error") or "tool reported failure")
    if isinstance(inner, str):
        return True, inner
    return True, str(inner)


def _register_tools() -> None:
    import tools as tools_package

    for module_info in pkgutil.iter_modules(tools_package.__path__):
        importlib.import_module(f"tools.{module_info.name}")
    importlib.import_module("local_agent_tools")


async def _run(max_metadata: int | None, *, skip_subsystem: bool) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    from memory.mem_config import code_index_root
    from tool_executor import execute_tool

    _register_tools()

    print("=== code.refresh_index ===")
    args: dict = {}
    if max_metadata is not None:
        args["max_metadata_files"] = max_metadata
    r1 = await execute_tool("code.refresh_index", args)
    ok1, body1 = _text_from_execute(r1)
    print("success:", ok1)
    print(body1)

    base = code_index_root()
    print(f"\nCache dir: {base}")
    for name in ("repo_overview.md", "module_map.json"):
        p = base / name
        print(f"  {name}: {'OK' if p.is_file() else 'missing'} ({p.stat().st_size if p.is_file() else 0} bytes)")

    print("\n=== code.repo_snapshot (summary) ===")
    r2 = await execute_tool("code.repo_snapshot", {"detail": "summary"})
    ok2, text = _text_from_execute(r2)
    print("success:", ok2)
    print(text[:1200])
    if len(text) > 1200:
        print("… (truncated in console)")

    ok3 = True
    out = ""
    if skip_subsystem:
        print("\n=== code.subsystem_overview (skipped) ===")
    else:
        print("\n=== code.subsystem_overview (memory) ===")
        r3 = await execute_tool("code.subsystem_overview", {"query": "memory"})
        ok3, out = _text_from_execute(r3)
        print("success:", ok3)
        print(out[:1500])
        if len(out) > 1500:
            print("… (truncated)")

    ok = ok1 and ok2 and ok3
    return 0 if ok else 1


def main() -> None:
    p = argparse.ArgumentParser(description="Smoke-test code.refresh_index / snapshot / subsystem_overview")
    p.add_argument(
        "--max-metadata",
        type=int,
        default=None,
        metavar="N",
        help="Pass through to refresh_index (omit = policy default; 0 = no code.metadata calls)",
    )
    p.add_argument(
        "--skip-subsystem",
        action="store_true",
        help="Do not run code.subsystem_overview (uses many code.metadata calls)",
    )
    args = p.parse_args()
    code = asyncio.run(_run(args.max_metadata, skip_subsystem=args.skip_subsystem))
    sys.exit(code)


if __name__ == "__main__":
    main()
