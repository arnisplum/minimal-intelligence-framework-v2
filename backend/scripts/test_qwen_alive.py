#!/usr/bin/env python3
"""One-shot check: DashScope reachable + policy qwen model callable.

Run from repo root or backend/:
  cd backend && .venv/bin/python scripts/test_qwen_alive.py

Exit 0 = model replied. Exit 1 = API error. Exit 2 = missing config.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Ensure backend/ is on path when run as scripts/test_qwen_alive.py
_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))


async def main() -> int:
    from openai import AsyncOpenAI

    from config import settings
    from policy_loader import get_llm_provider_spec

    key = settings.dashscope_api_key.strip()
    if not key:
        print("NO_KEY: Set DASHSCOPE_API_KEY in backend/.env")
        return 2
    spec = get_llm_provider_spec("qwen")
    if not spec:
        print("NO_POLICY: llm_providers.qwen in policy.json")
        return 2
    print("Endpoint:", spec.llm_base_url)
    print("Model:", spec.decision_model)
    try:
        client = AsyncOpenAI(api_key=key, base_url=spec.llm_base_url)
        r = await client.chat.completions.create(
            model=spec.decision_model,
            messages=[{"role": "user", "content": "Reply with exactly one word: pong"}],
            max_tokens=32,
        )
        out = (r.choices[0].message.content or "").strip()
        print("SUCCESS:", repr(out[:300]))
        if r.usage:
            print("Usage:", dict(r.usage))
        return 0
    except Exception as e:
        print("FAIL:", type(e).__name__)
        print(str(e)[:900])
        return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
