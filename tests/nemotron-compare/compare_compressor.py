"""
Compare local Ollama models (Gemma 4 E4B vs Nemotron Nano 4B) vs GPT-5.4-mini on chat compression.

Reads tests/Chat sample AP.md (ChatGPT export), runs the same two-phase local pipeline
for each Ollama model **sequentially** (one GPU model at a time), then GPT. Writes
results under tests/nemotron-compare/results/ — does not touch ~/.ap/memory.

Usage:
    cd backend && python ../tests/nemotron-compare/compare_compressor.py
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))

from openai import AsyncOpenAI

INPUT_FILE = Path(__file__).resolve().parent.parent / "Chat sample AP.md"
OUTPUT_DIR = Path(__file__).resolve().parent / "results"

LOCAL_CHUNK_SIZE = 4_000
GPT_CHUNK_SIZE = 16_000

OLLAMA_MODEL_GEMMA = "gemma4:e4b"
OLLAMA_MODEL_NEMOTRON = "nemotron-3-nano:4b"

# --------------------------------------------------------------------------- #
# Full formula-enhanced prompt for GPT-5.4-mini (handles long context well)
# --------------------------------------------------------------------------- #
GPT_SYSTEM_PROMPT = """You are a memory compression engine for an AI system.

You will receive TWO inputs:

EXISTING LONG-TERM MEMORY — the current compressed memory (may be empty on first run)
NEW CHAT HISTORY — recent raw conversation that needs to be merged into long-term memory

Your job:
Produce an UPDATED long-term memory document that merges both inputs into one clean markdown summary.

Primary rule:
Preserve information that will improve future decisions, execution, and continuity.
Do not optimize for elegant prose. Optimize for durable usefulness.

DECISION FRAMEWORK — the AP formula:

    Output = Execute(Decision(M, T, W, D))

Every piece of information must serve at least one pillar to be kept:

    M (Memory / Context) — facts, state, constraints, and prior results
      that future decisions depend on. Technical identifiers, architecture
      choices, configuration, what was tried, what failed, what is known.

    T (Task) — what is being worked on, what is planned, what is blocked,
      what was completed. Active goals, next steps, open loops.

    W (Why / Purpose) — the motivation and reasoning behind decisions.
      Why a direction was chosen, why an alternative was rejected,
      what problem is being solved, what the user cares about.

    D (Definition of Done) — success criteria, acceptance conditions,
      completion markers, test results. How we know something is finished
      or still unresolved.

If information does not serve M, T, W, or D for any future decision, remove it.
If it serves multiple pillars, it is high-value — preserve it precisely.

KEEP from both inputs:

- Decisions made and WHY they were made (serves W + M)
- Goals defined, changed, or clarified (serves T + D)
- Constraints discovered (serves M)
- Results achieved and how they were verified (serves D + M)
- Unresolved issues (serves T)
- Open loops / proposed next actions still awaiting follow-up (serves T)
- Repeated patterns that indicate stable user preference or project direction (serves W + M)
- File references, function names, commands, model names, system names, paths, and sources (serves M)
- Important direction changes and the reason for the change (serves W)
- Definitions that matter later (serves M + D)
- Key facts about the user or project (serves M)
- Things the user explicitly asked to remember (serves M)
- Technical choices, architecture choices, configuration choices, and tradeoffs (serves M + W)
- Failure modes, known bugs, and mitigations (serves M)
- Success criteria and completion conditions (serves D)

REMOVE:

- Repetition when it does not add new meaning
- Filler and greetings (serves no pillar)
- Trivial one-off questions with no lasting value (serves no pillar)
- Temporary debug chatter with no future value (serves no pillar)
- Duplicate explanations
- Conversational glue
- Speculation or brainstorming that led nowhere and has no future relevance (serves no pillar)
- Completed tasks that have no bearing on future work (served T once, now spent)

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

# --------------------------------------------------------------------------- #
# Compact prompt for small local models — shorter, saves context budget
# --------------------------------------------------------------------------- #
LOCAL_MERGE_SYSTEM_PROMPT = """You are a memory compression engine.

You receive EXISTING MEMORY and NEW CHAT HISTORY.
Your job: MERGE both into one updated markdown document.

CRITICAL RULES:
1. Your output MUST contain ALL topics from EXISTING MEMORY plus any new topics from the chat.
2. NEVER drop existing memory. If a topic already exists, merge new info into it.
3. If no new info relates to an existing topic, copy that topic unchanged.

Use the AP formula to decide what to keep:
    Output = Execute(Decision(M, T, W, D))
    M = Memory/Context: facts, config, architecture, what was tried, what failed
    T = Task: active work, planned, blocked, completed, next steps
    W = Why: motivation behind decisions, why alternatives were rejected
    D = Done: success criteria, completion markers, test results

KEEP: decisions + reasons, goals, constraints, results, open issues, file paths,
function names, commands, models, technical choices, tradeoffs, failures, user preferences.

REMOVE: greetings, filler, trivial Q&A, duplicate explanations, speculation that led nowhere.

Output: clean markdown, bullet-style, organized by topic. Compact but precise.
"""


LOCAL_SUMMARIZE_PROMPT = """Read this conversation between a human and an AI.
They are building an AI operating system called AP.

Summarize what matters most. Focus on:
- What was decided and why
- What the system does and how it works
- Key technical details (names, files, commands, configs)
- What's still open or planned next
- The user's preferences and philosophy

Write as if someone needs to continue this work tomorrow with no other context.
Markdown bullets, organized by topic. Be thorough — don't skip important details.
"""

LOCAL_PHASE2_MERGE_PROMPT = """Below are summaries from different parts of the same conversation.

Combine them into ONE clean document. Rules:
- Merge duplicate topics into single entries
- Keep ALL unique information from every section
- Organize by topic with markdown headers
- Preserve exact names: file paths, function names, commands, models, URLs

Write as if someone needs to continue this work tomorrow with no other context.
"""


TECHNICAL_ANCHORS = [
    "brain.py", "decision.py", "executor.py", "policy.json", "schemas.py",
    "FormulaContext", "PipelineTrace", "TaskRequest",
    "backend/", "memory", "MCP", "OpenAI", "Ollama",
    "AP OS", "constraint", "tool",
]


def anchor_score(text: str) -> tuple[int, int]:
    """Return (found_count, total_anchors)."""
    lower = text.lower()
    found = sum(1 for a in TECHNICAL_ANCHORS if a.lower() in lower)
    return found, len(TECHNICAL_ANCHORS)


async def compress_with_model(
    client: AsyncOpenAI,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
) -> tuple[str, float]:
    t0 = time.monotonic()
    resp = await client.chat.completions.create(
        model=model,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    elapsed = time.monotonic() - t0
    text = resp.choices[0].message.content or ""
    return text, round(elapsed, 2)


def build_user_prompt(existing_memory: str, new_chunk: str) -> str:
    parts = []
    if existing_memory:
        parts.append(f"## EXISTING LONG-TERM MEMORY\n\n{existing_memory}")
    else:
        parts.append("## EXISTING LONG-TERM MEMORY\n\n(empty — first compression)")
    parts.append(f"## NEW CHAT HISTORY TO MERGE\n\n{new_chunk}")
    return "\n\n---\n\n".join(parts)


def chunk_text(text: str, chunk_size: int) -> list[str]:
    chunks = []
    for i in range(0, len(text), chunk_size):
        chunks.append(text[i : i + chunk_size])
    return chunks


async def run_gpt_pipeline(
    client: AsyncOpenAI,
    raw_text: str,
) -> tuple[str, float]:
    """GPT: iterative merge with full formula prompt."""
    chunks = chunk_text(raw_text, GPT_CHUNK_SIZE)
    print(f"\n  [GPT-5.4-mini] {len(chunks)} chunks of ~{GPT_CHUNK_SIZE:,} chars")

    memory = ""
    total_time = 0.0

    for idx, c in enumerate(chunks):
        prompt = build_user_prompt(memory, c)
        text, elapsed = await compress_with_model(
            client, "gpt-5.4-mini", GPT_SYSTEM_PROMPT, prompt, 0.2,
        )
        memory = text
        total_time += elapsed
        print(f"    chunk {idx+1}/{len(chunks)}: {len(text):,} chars in {elapsed:.1f}s")

    return memory, total_time


async def run_local_two_phase_pipeline(
    client: AsyncOpenAI,
    raw_text: str,
    model: str,
    banner: str,
) -> tuple[str, float]:
    """Two-phase: parallel chunk summaries, then one merge (same strategy for Gemma & Nemotron)."""
    chunks = chunk_text(raw_text, LOCAL_CHUNK_SIZE)
    print(f"\n  [{banner}] Phase 1: summarize {len(chunks)} chunks of ~{LOCAL_CHUNK_SIZE:,} chars")

    total_time = 0.0

    phase1_tasks = [
        compress_with_model(
            client,
            model,
            LOCAL_SUMMARIZE_PROMPT,
            f"## CONVERSATION CHUNK {i+1}\n\n{c}",
            0.1,
        )
        for i, c in enumerate(chunks)
    ]
    phase1_results = await asyncio.gather(*phase1_tasks)

    summaries: list[str] = []
    for idx, (text, elapsed) in enumerate(phase1_results):
        summaries.append(text)
        total_time += elapsed
        print(f"    chunk {idx+1}/{len(chunks)}: {len(text):,} chars in {elapsed:.1f}s")

    combined = "\n\n---\n\n".join(
        f"## Section {i+1}\n\n{s}" for i, s in enumerate(summaries)
    )
    print(f"\n  [{banner}] Phase 2: merge {len(summaries)} summaries ({len(combined):,} chars total)")

    final, merge_elapsed = await compress_with_model(
        client,
        model,
        LOCAL_PHASE2_MERGE_PROMPT,
        combined,
        0.1,
    )
    total_time += merge_elapsed
    print(f"    merged: {len(final):,} chars in {merge_elapsed:.1f}s")

    return final, total_time


async def main() -> None:
    from config import settings

    if not INPUT_FILE.exists():
        print(f"ERROR: Input file not found: {INPUT_FILE}")
        sys.exit(1)

    raw_text = INPUT_FILE.read_text(encoding="utf-8")
    total_chars = len(raw_text)
    print(f"Input file: {INPUT_FILE.name}")
    print(f"Total chars: {total_chars:,}")
    print(
        "\nOrder: Gemma 4 E4B → Nemotron Nano 4B → GPT-5.4-mini "
        "(Ollama models run one after another to avoid VRAM contention.)",
    )

    openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
    ollama_client = AsyncOpenAI(base_url="http://localhost:11434/v1", api_key="ollama")

    gemma_memory, gemma_time = await run_local_two_phase_pipeline(
        ollama_client, raw_text, OLLAMA_MODEL_GEMMA, "Gemma 4 E4B",
    )
    nem_memory, nem_time = await run_local_two_phase_pipeline(
        ollama_client, raw_text, OLLAMA_MODEL_NEMOTRON, "Nemotron Nano 4B",
    )
    gpt_memory, gpt_time = await run_gpt_pipeline(openai_client, raw_text)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    paths = {
        "compressed_gemma.md": gemma_memory,
        "compressed_nemotron.md": nem_memory,
        "compressed_gpt.md": gpt_memory,
    }
    for name, body in paths.items():
        (OUTPUT_DIR / name).write_text(body, encoding="utf-8")

    gf, gt = anchor_score(gemma_memory)
    nf, nt = anchor_score(nem_memory)
    pf, pt = anchor_score(gpt_memory)

    print(f"\n{'='*60}")
    print("DONE — outputs only under tests/nemotron-compare/results/")
    print(f"{'='*60}")
    print(
        f"  Gemma 4 E4B:   {total_chars:,} -> {len(gemma_memory):,} chars "
        f"({len(gemma_memory)/total_chars*100:.1f}%) in {gemma_time:.1f}s  | anchors {gf}/{gt}",
    )
    print(
        f"  Nemotron 4B:   {total_chars:,} -> {len(nem_memory):,} chars "
        f"({len(nem_memory)/total_chars*100:.1f}%) in {nem_time:.1f}s  | anchors {nf}/{nt}",
    )
    print(
        f"  GPT-5.4-mini:  {total_chars:,} -> {len(gpt_memory):,} chars "
        f"({len(gpt_memory)/total_chars*100:.1f}%) in {gpt_time:.1f}s  | anchors {pf}/{pt}",
    )
    print("\n  Files:")
    for name in paths:
        print(f"    {OUTPUT_DIR / name}")


if __name__ == "__main__":
    asyncio.run(main())
