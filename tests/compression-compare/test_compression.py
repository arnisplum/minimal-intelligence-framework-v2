"""
Side-by-side compression comparison: GPT-5.4 vs llama3 (Ollama).

Loads real chat data, runs the same compression prompt through both models,
and prints both outputs with comparison stats.

Usage:
    cd "Minimal Intelligence Framework v2/tests/compression-compare"
    python test_compression.py
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from openai import AsyncOpenAI

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "backend"
ENV_FILE = BACKEND_DIR / ".env"
RAW_CHAT = Path.home() / ".ap/memory/project/default/chat_history/raw/gui.jsonl"
COMPACT_CHAT = Path.home() / ".ap/memory/project/default/chat_history/compact/gui.md"
OUTPUT_DIR = Path(__file__).resolve().parent / "results"

# ---------------------------------------------------------------------------
# Load .env manually (no dependency on dotenv)
# ---------------------------------------------------------------------------

def _load_env(path: Path) -> dict[str, str]:
    env = {}
    if not path.exists():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env

_env = _load_env(ENV_FILE)
OPENAI_API_KEY = _env.get("OPENAI_API_KEY", os.environ.get("OPENAI_API_KEY", ""))

# ---------------------------------------------------------------------------
# Compression system prompt (same as production)
# ---------------------------------------------------------------------------

COMPRESS_SYSTEM_PROMPT = """You are a memory compression engine for an AI system.

You will receive TWO inputs:

EXISTING LONG-TERM MEMORY — the current compressed memory (may be empty on first run)
NEW CHAT HISTORY — recent raw conversation that needs to be merged into long-term memory

Your job:
Produce an UPDATED long-term memory document that merges both inputs into one clean markdown summary.

Primary rule:
Preserve information that will improve future decisions, execution, and continuity.
Do not optimize for elegant prose. Optimize for durable usefulness.

KEEP from both inputs:

- Decisions made
- Goals defined, changed, or clarified
- Constraints discovered
- Results achieved
- Unresolved issues
- Open loops / proposed next actions still awaiting follow-up
- Repeated patterns that indicate stable user preference or project direction
- File references, function names, commands, model names, system names, paths, and sources
- Important direction changes
- Definitions that matter later
- Key facts about the user or project
- Things the user explicitly asked to remember
- Technical choices, architecture choices, configuration choices, and tradeoffs
- Failure modes, known bugs, and mitigations

REMOVE:

- Repetition when it does not add new meaning
- Filler and greetings
- Trivial one-off questions with no lasting value
- Temporary debug chatter with no future value
- Duplicate explanations
- Conversational glue
- Speculation or brainstorming that led nowhere and has no future relevance

IMPORTANT PRESERVATION RULES:

- Preserve exact technical identifiers when they matter:
  file paths, filenames, function names, class names, commands, models, ports, URLs, config keys
- Do not replace precise technical facts with vague paraphrases
- Do not turn tentative ideas into confirmed facts
- Keep confirmed facts separate from assumptions or inferences
- If the same topic appears in both inputs, merge it into one stronger entry rather than keeping duplicates
- If a topic is still unresolved, keep the unresolved status visible
- If the user or system changed direction, preserve the new direction and remove outdated direction only if it is clearly superseded
- If new information contradicts existing memory, prefer the newer information and note the change. Do not silently overwrite without making the update visible.

Output requirements:

- Output clean markdown organized by topic
- Be concise, but do not omit durable technical anchors
- Prefer bullet-style compactness over long prose
- Write for future retrieval and decision support, not for human storytelling
- Preserve the most actionable and reusable information first

The output will become long-term memory for future conversations.
It must remain compact, reliable, and useful for future planning and execution.
"""

MAX_INPUT_CHARS = 16_000

# ---------------------------------------------------------------------------
# Build the same prompt the compressor builds
# ---------------------------------------------------------------------------

def build_prompt() -> str:
    existing = ""
    if COMPACT_CHAT.exists():
        existing = COMPACT_CHAT.read_text(encoding="utf-8")

    raw = ""
    if RAW_CHAT.exists():
        raw = RAW_CHAT.read_text(encoding="utf-8")

    parts = []
    if existing:
        parts.append(f"## EXISTING LONG-TERM MEMORY\n\n{existing[:MAX_INPUT_CHARS // 4]}")
    else:
        parts.append("## EXISTING LONG-TERM MEMORY\n\n(empty — this is the first compression)")

    parts.append(f"## NEW CHAT HISTORY TO MERGE\n\n{raw[:MAX_INPUT_CHARS]}")

    return "\n\n---\n\n".join(parts)


# ---------------------------------------------------------------------------
# Run compression on one model
# ---------------------------------------------------------------------------

async def compress_with(
    client: AsyncOpenAI,
    model: str,
    user_prompt: str,
    label: str,
) -> tuple[str, float]:
    print(f"\n{'='*60}")
    print(f"  Running: {label} ({model})")
    print(f"{'='*60}")

    t0 = time.perf_counter()
    try:
        response = await client.chat.completions.create(
            model=model,
            temperature=0.1,
            messages=[
                {"role": "system", "content": COMPRESS_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        result = response.choices[0].message.content or ""
        elapsed = time.perf_counter() - t0
        print(f"  Done in {elapsed:.1f}s ({len(result)} chars)")
        return result, elapsed
    except Exception as e:
        elapsed = time.perf_counter() - t0
        print(f"  FAILED after {elapsed:.1f}s: {e}")
        return f"ERROR: {e}", elapsed


# ---------------------------------------------------------------------------
# Comparison helpers
# ---------------------------------------------------------------------------

TECHNICAL_ANCHORS = [
    "brain.py", "decision.py", "constraint.py", "executor.py",
    "retriever.py", "policy.json", "schemas.py", "compressor.py",
    "FormulaContext", "DecisionResult", "ConstraintResult", "ExecutionResult",
    "PipelineTrace", "TaskRequest",
    "backend/memory", "~/.ap/memory",
    "filesystem.read", "filesystem.write", "filesystem.mkdir",
    "web.search", "code.analyze", "code.read",
    "llama3", "gpt-5.4", "gpt-4o-mini",
    "Ollama", "AsyncOpenAI",
    "plan_id", "approval",
    "AP Test v1",
]

def check_anchors(text: str) -> tuple[list[str], list[str]]:
    found = [a for a in TECHNICAL_ANCHORS if a.lower() in text.lower()]
    missing = [a for a in TECHNICAL_ANCHORS if a.lower() not in text.lower()]
    return found, missing


def print_comparison(gpt_out: str, ollama_out: str, gpt_time: float, ollama_time: float, input_chars: int):
    print(f"\n{'='*60}")
    print("  COMPARISON STATS")
    print(f"{'='*60}")
    print(f"  Input chars:      {input_chars:,}")
    print(f"  GPT output:       {len(gpt_out):,} chars  ({gpt_time:.1f}s)")
    print(f"  Ollama output:    {len(ollama_out):,} chars  ({ollama_time:.1f}s)")
    print(f"  GPT ratio:        {len(gpt_out)/max(input_chars,1)*100:.1f}%")
    print(f"  Ollama ratio:     {len(ollama_out)/max(input_chars,1)*100:.1f}%")

    print(f"\n  --- Technical anchor preservation ---")
    gpt_found, gpt_missing = check_anchors(gpt_out)
    oll_found, oll_missing = check_anchors(ollama_out)
    print(f"  GPT preserved:    {len(gpt_found)}/{len(TECHNICAL_ANCHORS)}")
    print(f"  Ollama preserved: {len(oll_found)}/{len(TECHNICAL_ANCHORS)}")

    if gpt_missing:
        print(f"  GPT missing:      {', '.join(gpt_missing[:10])}")
    if oll_missing:
        print(f"  Ollama missing:   {', '.join(oll_missing[:10])}")

    only_in_gpt = set(gpt_found) - set(oll_found)
    only_in_ollama = set(oll_found) - set(gpt_found)
    if only_in_gpt:
        print(f"  Only GPT kept:    {', '.join(sorted(only_in_gpt))}")
    if only_in_ollama:
        print(f"  Only Ollama kept: {', '.join(sorted(only_in_ollama))}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading chat data...")
    user_prompt = build_prompt()
    print(f"  Prompt length: {len(user_prompt):,} chars")

    if not OPENAI_API_KEY:
        print("ERROR: No OPENAI_API_KEY found in .env")
        return

    client = AsyncOpenAI(api_key=OPENAI_API_KEY, timeout=120.0)

    models = [
        ("gpt-5.4", "GPT-5.4 (baseline)"),
        ("gpt-4o-mini", "GPT-4o-mini"),
        ("gpt-5.4-mini", "GPT-5.4-mini"),
    ]

    results = {}
    for model_id, label in models:
        out, t = await compress_with(client, model_id, user_prompt, label)
        results[model_id] = (out, t, label)

    base_out, base_time, _ = results["gpt-5.4"]
    for model_id, label in models[1:]:
        out, t, lbl = results[model_id]
        print(f"\n  >>> {lbl} vs GPT-5.4 <<<")
        print_comparison(base_out, out, base_time, t, len(user_prompt))

    for model_id, (out, t, label) in results.items():
        fname = model_id.replace(".", "").replace("-", "_") + "_output.md"
        fpath = OUTPUT_DIR / fname
        fpath.write_text(out, encoding="utf-8")
        print(f"  Saved: {fpath.name} ({len(out):,} chars)")

    print(f"\n  All outputs in: {OUTPUT_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
