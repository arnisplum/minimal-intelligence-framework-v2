"""
Compare Nemotron Nano 4B (local Ollama) vs GPT-5.4-mini (OpenAI) on memory classification.

Reads real conversation turns from raw chat history, runs the same classifier prompt
through both models, and compares outputs.

Usage:
    cd backend && python ../tests/nemotron-compare/compare_classifier.py
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))

from openai import AsyncOpenAI

CLASSIFY_SYSTEM_PROMPT = """You are a memory classification engine for an AI system.

Given an interaction observation, classify it for memory storage.

Return JSON with these fields:
- memory_type: "project" | "personal" | "system" | "ignore"
  - project: relates to the current project work, decisions, architecture, code
  - personal: relates to the user's preferences, identity, or habits
  - system: relates to the environment, tools, or runtime
  - ignore: greetings, trivial Q&A, filler, one-off noise, simple action requests
- importance: float 0.0 to 1.0 (how much this matters for future decisions)
- sensitivity: "normal" | "personal" | "sensitive" | "restricted"
- write_mode: "append" (always for chat history) 
- promotion_candidate: true if this contains a decision, preference, pattern, or durable fact that should persist long-term
- summary: one sentence capturing what matters (empty string if ignore)

Rules:
- Greetings, small talk, and trivial questions = ignore, importance 0.0
- Simple math, trivia, and one-off questions with no project context = ignore
- Short confirmations like "yes", "ok", "proceed", "do it", "execute the plan" = ignore
- Casual requests like "play music", "open youtube", "show me X" = ignore
- Requests for simple output formatting like "make a diagram", "add a number" = ignore
- Architecture decisions, project direction changes = project, high importance
- User expressing preferences or work habits = personal
- Tool/environment discoveries that reveal new capabilities or bugs = system
- When in doubt, prefer ignore over noise storage
- promotion_candidate should be true ONLY for durable facts, decisions, or patterns — not for routine actions
"""

RAW_DIR = Path.home() / ".ap" / "memory" / "project" / "default" / "chat_history" / "raw"
OUTPUT_DIR = Path(__file__).resolve().parent / "results"


def load_turns(max_turns: int = 30) -> list[dict]:
    """Load diverse turns from raw chat history."""
    turns = []
    for f in sorted(RAW_DIR.glob("*.jsonl")):
        with open(f) as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    if entry.get("user_input") and entry.get("ai_output"):
                        turns.append(entry)
                except json.JSONDecodeError:
                    continue
    # Sample evenly across the full set
    if len(turns) > max_turns:
        step = len(turns) // max_turns
        turns = [turns[i * step] for i in range(max_turns)]
    return turns


def build_user_prompt(entry: dict) -> str:
    return (
        f"User said: {entry.get('user_input', '')}\n"
        f"AI intent: {entry.get('intent', '')}\n"
        f"Mode: {entry.get('mode', '')}\n"
        f"Capability: {entry.get('capability') or 'none'}\n"
        f"Success: {entry.get('success', '')}\n"
        f"AI output (truncated): {entry.get('ai_output', '')[:500]}"
    )


async def classify_with_model(client: AsyncOpenAI, model: str, user_prompt: str) -> dict:
    try:
        t0 = time.monotonic()
        resp = await client.chat.completions.create(
            model=model,
            temperature=0.1,
            messages=[
                {"role": "system", "content": CLASSIFY_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )
        elapsed = time.monotonic() - t0
        raw = resp.choices[0].message.content or "{}"
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines)
        data = json.loads(text)
        data["_latency_s"] = round(elapsed, 2)
        return data
    except Exception as e:
        return {"_error": str(e), "_latency_s": -1}


async def main():
    from config import settings

    openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
    ollama_client = AsyncOpenAI(base_url="http://localhost:11434/v1", api_key="ollama")

    nemotron_model = "nemotron-3-nano:4b"
    gpt_model = "gpt-5.4-mini"

    turns = load_turns(30)
    print(f"Loaded {len(turns)} turns for comparison\n")

    results = []
    agreements = {"memory_type": 0, "importance_close": 0, "promotion": 0}
    total_nemotron_time = 0.0
    total_gpt_time = 0.0

    for i, entry in enumerate(turns):
        prompt = build_user_prompt(entry)
        user_short = entry["user_input"][:80]

        nemotron_out, gpt_out = await asyncio.gather(
            classify_with_model(ollama_client, nemotron_model, prompt),
            classify_with_model(openai_client, gpt_model, prompt),
        )

        n_type = nemotron_out.get("memory_type", "?")
        g_type = gpt_out.get("memory_type", "?")
        n_imp = float(nemotron_out.get("importance", -1))
        g_imp = float(gpt_out.get("importance", -1))
        n_promo = nemotron_out.get("promotion_candidate", None)
        g_promo = gpt_out.get("promotion_candidate", None)
        n_lat = nemotron_out.get("_latency_s", -1)
        g_lat = gpt_out.get("_latency_s", -1)

        type_match = n_type == g_type
        imp_close = abs(n_imp - g_imp) <= 0.2
        promo_match = n_promo == g_promo

        if type_match:
            agreements["memory_type"] += 1
        if imp_close:
            agreements["importance_close"] += 1
        if promo_match:
            agreements["promotion"] += 1

        if n_lat > 0:
            total_nemotron_time += n_lat
        if g_lat > 0:
            total_gpt_time += g_lat

        marker = "✓" if (type_match and imp_close and promo_match) else "✗"
        print(f"[{i+1:2d}/{len(turns)}] {marker} type={n_type}/{g_type}  imp={n_imp:.1f}/{g_imp:.1f}  promo={n_promo}/{g_promo}  lat={n_lat:.1f}s/{g_lat:.1f}s  | {user_short}")

        results.append({
            "turn": i + 1,
            "user_input": entry["user_input"][:120],
            "nemotron": nemotron_out,
            "gpt": gpt_out,
            "agree_type": type_match,
            "agree_importance": imp_close,
            "agree_promotion": promo_match,
        })

    total = len(turns)
    print(f"\n{'='*70}")
    print(f"RESULTS: {total} turns compared")
    print(f"{'='*70}")
    print(f"  memory_type agreement:  {agreements['memory_type']}/{total} ({agreements['memory_type']/total*100:.0f}%)")
    print(f"  importance ±0.2:        {agreements['importance_close']}/{total} ({agreements['importance_close']/total*100:.0f}%)")
    print(f"  promotion agreement:    {agreements['promotion']}/{total} ({agreements['promotion']/total*100:.0f}%)")
    full_agree = sum(1 for r in results if r["agree_type"] and r["agree_importance"] and r["agree_promotion"])
    print(f"  full agreement:         {full_agree}/{total} ({full_agree/total*100:.0f}%)")
    print(f"  avg latency nemotron:   {total_nemotron_time/total:.2f}s")
    print(f"  avg latency gpt:        {total_gpt_time/total:.2f}s")

    threshold = 0.85
    passed = (agreements["memory_type"] / total) >= threshold
    print(f"\n  PASS (memory_type >= {threshold*100:.0f}%): {'YES ✓' if passed else 'NO ✗'}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUTPUT_DIR / "classifier_comparison.json"
    with open(out_file, "w") as f:
        json.dump({
            "total_turns": total,
            "agreements": agreements,
            "full_agreement": full_agree,
            "avg_latency_nemotron": round(total_nemotron_time / total, 2),
            "avg_latency_gpt": round(total_gpt_time / total, 2),
            "pass_threshold": threshold,
            "passed": passed,
            "details": results,
        }, f, indent=2)
    print(f"\n  Full results saved to: {out_file}")


if __name__ == "__main__":
    asyncio.run(main())
