"""
Mini compression test: ~10 chat turns + short existing memory, GPT-5.4-mini vs Gemma 4 E4B.

Includes intentional noise (weather, small talk) to see if the model drops filler while
keeping project-relevant facts. Does not touch ~/.ap/memory.

Usage:
    cd backend && python ../tests/compression-compare/mini_gpt_vs_gemma.py
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))

from openai import AsyncOpenAI

OUTPUT_DIR = Path(__file__).resolve().parent / "results"

# Prompt tuned for a *small* batch: merge + filter noise in one pass.
MINI_SYSTEM_PROMPT = """You are a memory compression engine for an AI assistant (AP OS).

You receive TWO inputs:
1) EXISTING LONG-TERM MEMORY — already compressed notes (may be short).
2) NEW CHAT BATCH — about 10 recent user/assistant exchanges, including some noise.

Your job:
- Produce ONE updated markdown document that merges the existing memory with what matters from the new batch.
- **Remove** from the new batch: weather small talk, generic greetings, "thanks/ok" with no new information,
  random trivia unrelated to the project, and filler that does not help future work.
- **Keep** (from new batch + existing): decisions, preferences, architecture or tooling mentions,
  file/module names, open tasks, constraints, bugs, and anything the user asked to remember for the project.

Rules:
- Do not invent project facts that are not implied by the inputs.
- If the new batch contradicts existing memory, prefer the newer information and note the change briefly.
- Stay compact: bullets and short sections are fine.
- Output markdown only, no preamble like "Here is the summary".
"""

# Short prior memory (simulates one prior compression).
EXISTING_MEMORY = """## Prior memory

- User is building **AP OS**: pipeline is understand → decide → constrain → execute → remember.
- **Constraint layer** must stay pure Python (no LLM).
- User prefers **Qwen 3.6 Plus** for cost on executor; decision layer uses native tool calling.
"""

# 10 user/assistant pairs: mix of signal + noise.
CHAT_TURNS: list[tuple[str, str]] = [
    (
        "We should add mid-loop compression in the agent loop so token usage does not explode.",
        "Agreed — compress older tool results in-place after each iteration, keep the last few at full size.",
    ),
    (
        "What's the weather today in Reykjavik?",
        "I do not have live weather data. For Reykjavik you can check a weather site or app.",
    ),
    (
        "Remember: max_tokens_per_request is 200k in policy now.",
        "Noted — cost_tracking.max_tokens_per_request raised to 200000 for long agent runs.",
    ),
    (
        "ok thanks",
        "You're welcome.",
    ),
    (
        "The treesitter fallback for code.read should try filesystem.read if get_file fails.",
        "Implemented in mcp_treesitter.py — log a warning then fall back to filesystem MCP.",
    ),
    (
        "lol nice",
        "Glad it helps.",
    ),
    (
        "Phase 13 is code intelligence — live repo overview files under ~/.ap/memory/code/ eventually.",
        "Captured — Phase 13 plan: indexer + Gemma for summaries + prompt builder; no Sourcegraph for this repo size.",
    ),
    (
        "What is 7 * 8?",
        "56.",
    ),
    (
        "Do not use Neo4j for the first version; JSON module map is enough.",
        "Understood — avoid Neo4j v1; use JSON artifacts from tree-sitter + local LLM.",
    ),
    (
        "Good morning!",
        "Good morning — what would you like to work on?",
    ),
]


def build_user_prompt() -> str:
    lines = ["## EXISTING LONG-TERM MEMORY\n", EXISTING_MEMORY.strip(), "\n"]
    lines.append("\n---\n\n## NEW CHAT BATCH (10 exchanges)\n")
    for i, (user, assistant) in enumerate(CHAT_TURNS, start=1):
        lines.append(f"\n### Turn {i}\n")
        lines.append(f"User: {user}\n")
        lines.append(f"Assistant: {assistant}\n")
    return "".join(lines)


async def run_model(
    client: AsyncOpenAI,
    model: str,
    label: str,
    user_prompt: str,
) -> tuple[str, float]:
    t0 = time.perf_counter()
    resp = await client.chat.completions.create(
        model=model,
        temperature=0.2,
        messages=[
            {"role": "system", "content": MINI_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    )
    elapsed = time.perf_counter() - t0
    text = resp.choices[0].message.content or ""
    return text.strip(), elapsed


def score_output(text: str) -> dict[str, bool]:
    """Heuristic checks — what we hope to see or not see."""
    lower = text.lower()
    return {
        "mentions_agent_compression": "mid-loop" in lower or "compress" in lower,
        "mentions_200k_or_policy": "200" in text or "token" in lower,
        "mentions_treesitter_fallback": "treesitter" in lower or "filesystem" in lower,
        "mentions_phase13_or_json": "phase 13" in lower or "neo4j" in lower or "json" in lower,
        "weather_dropped": "reykjavik" not in lower and "weather" not in lower,
        "trivia_56_dropped": "56" not in text and "7 * 8" not in text,
        "filler_morning_dropped": "good morning" not in lower,
    }


async def main() -> None:
    from config import settings

    user_prompt = build_user_prompt()
    print(f"User prompt length: {len(user_prompt):,} chars ({len(CHAT_TURNS)} turns)\n")

    openai_client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=120.0)
    ollama_client = AsyncOpenAI(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        timeout=300.0,
    )

    gpt_task = run_model(openai_client, "gpt-5.4-mini", "GPT-5.4-mini", user_prompt)
    gemma_task = run_model(ollama_client, "gemma4:e4b", "Gemma 4 E4B", user_prompt)

    (gpt_out, gpt_t), (gemma_out, gemma_t) = await asyncio.gather(gpt_task, gemma_task)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "mini_compressed_gpt.md").write_text(gpt_out + "\n", encoding="utf-8")
    (OUTPUT_DIR / "mini_compressed_gemma.md").write_text(gemma_out + "\n", encoding="utf-8")

    print("=" * 60)
    print("RESULTS (heuristic checks)")
    print("=" * 60)
    for label, out, elapsed in (
        ("GPT-5.4-mini", gpt_out, gpt_t),
        ("Gemma 4 E4B", gemma_out, gemma_t),
    ):
        s = score_output(out)
        print(f"\n{label} — {len(out):,} chars in {elapsed:.1f}s")
        for k, v in s.items():
            print(f"  {k}: {'✓' if v else '✗'}")

    print(f"\nSaved:\n  {OUTPUT_DIR / 'mini_compressed_gpt.md'}\n  {OUTPUT_DIR / 'mini_compressed_gemma.md'}")


if __name__ == "__main__":
    asyncio.run(main())
