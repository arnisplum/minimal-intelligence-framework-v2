#!/usr/bin/env python3
"""One-off: verify Exa MCP stdio connection and web_search_exa (no secrets printed)."""

from __future__ import annotations

import asyncio
import os
import sys

# Run from backend/ so .env resolves
_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)
os.chdir(_BACKEND)


async def main() -> None:
    from config import settings
    from mcp_client import MCPClient

    key = (settings.exa_api_key or "").strip()
    if not key:
        print("FAIL: EXA_API_KEY is empty in .env")
        return

    print(f"EXA_API_KEY: set ({len(key)} chars)")
    print(f"MCP command: {settings.exa_mcp_command!r}")
    print(f"MCP args: {settings.exa_mcp_args!r}")

    exa_args = [a.strip() for a in settings.exa_mcp_args.split(",")]
    env = {**os.environ, "EXA_API_KEY": settings.exa_api_key}
    client = MCPClient()

    try:
        await client.connect_stdio(
            "exa",
            command=settings.exa_mcp_command,
            args=exa_args,
            env=env,
        )
    except Exception as e:
        print(f"FAIL: connect_stdio: {e!r}")
        return

    session = client._servers["exa"].session
    tools = await session.list_tools()
    names = [t.name for t in tools.tools]
    print(f"Connected. Tools ({len(names)}): {names[:12]}{'...' if len(names) > 12 else ''}")
    if "web_search_exa" not in names:
        print("FAIL: web_search_exa not in tool list — bridge expects this name")
        await client.disconnect_all()
        return

    queries = [
        "openai homepage",
        "Suno AI music API developer",
        "Suno API official access 2024 unofficial wrapper python library stable",
    ]
    for q in queries:
        print(f"\n--- web_search_exa query={q!r} ---")
        r = await client.call_tool("exa", "web_search_exa", {"query": q})
        print(f"  success={r['success']!r}")
        if r.get("error"):
            print(f"  error={r['error']!r}")
        body = (r.get("result") or "")[:800]
        print(f"  result_len={len(r.get('result') or '')} preview={body!r}")

    await client.disconnect_all()
    print("\nDone.")


if __name__ == "__main__":
    asyncio.run(main())
