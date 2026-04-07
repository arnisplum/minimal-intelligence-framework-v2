# Phase 13 — Code Intelligence & Live Context System

## Problem

Agent loops hit 170k tokens researching the AP codebase because the model must *discover* structure in real-time via repeated tool calls. Each iteration sends full tool results back, compounding token usage until the budget kills the loop before it can synthesize an answer.

The local model (Nemotron Nano 4B) is limited: 4K context window, no native tool calling, no thinking mode. It can only process small text snippets for memory classification.

## Goal

Build a continuously-updating code understanding layer that:
- Pre-computes structural knowledge so the agent starts informed
- Compresses tool results mid-loop so token budgets aren't wasted
- Uses a stronger local model (Gemma 4 E4B) for code summarization
- Feeds clean, relevant context to the cloud model automatically

## What Already Exists

| Layer | Current State | File |
|-------|--------------|------|
| File index | 195 files indexed at startup | `backend/code_awareness.py` |
| Fuzzy path resolution | Working | `backend/code_awareness.py` |
| Subsystem map | Hardcoded, 6 subsystems | `backend/code_awareness.py` |
| Tree-sitter AST | Working via MCP | `backend/tools/mcp_treesitter.py` |
| Architecture doc | Static, manual | `backend/prompts/self_knowledge.md` |
| Local LLM | Nemotron Nano 4B via Ollama | `backend/memory/llm.py` |
| System context tool | Working | `backend/tools/system_context.py` |
| Tool result truncation | 8000 char hard cut in agent loop | `backend/agent_loop.py:370` |
| Post-loop compression | Drops old tool results at synthesis | `backend/agent_loop.py:49` |

## What's Missing

1. **Mid-loop compression** — tool results accumulate uncompressed during the loop
2. **Token budget headroom** — 120k limit is too tight for research tasks
3. **Live knowledge files** — no auto-generated repo summaries
4. **Change detection** — no automatic re-indexing after edits
5. **Smart context selection** — prompt builder doesn't pull from code knowledge
6. **Capable local model** — Nemotron Nano 4B too limited for code understanding

---

## Phase 13A — Immediate Fix: Agent Loop Token Management

**Goal:** Make agent loops survive research-heavy tasks without hitting the token budget.

### Changes

#### 1. Raise token budget

File: `backend/policy.json` → `cost_tracking.max_tokens_per_request`

- Current: 120,000
- New: 200,000
- Reason: Qwen 3.6 Plus supports 131k context. With streaming overhead and multi-iteration accumulation, 200k gives enough room for 15-iteration research tasks.

Also raise `warn_at_tokens` from 30,000 → 50,000 to avoid noisy warnings on normal agent runs.

#### 2. Mid-loop tool result compression

File: `backend/agent_loop.py`

After each iteration's tool results are appended to `messages`, compress older tool results in-place. Keep the most recent N tool results at full fidelity; truncate older ones to a short summary.

This is different from `_compress_tool_history` (which only runs at synthesis time). Mid-loop compression keeps the *active* message list lean so the LLM sees less noise each iteration.

```python
def _compress_mid_loop(messages: list[dict], keep_recent: int = 4) -> None:
    """Compress older tool results in-place to save context tokens."""
    tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    if len(tool_indices) <= keep_recent:
        return
    for idx in tool_indices[:-keep_recent]:
        content = messages[idx].get("content", "")
        if len(content) > 500:
            messages[idx]["content"] = content[:300] + f"\n... [compressed, was {len(content)} chars]"
```

Call this at the end of each iteration, after all tool results for that iteration are appended.

#### 3. Raise max_tool_calls

File: `backend/policy.json` → `agent_loop.max_tool_calls`

- Current: 14
- New: 20
- Reason: Research tasks legitimately need 15+ tool calls. With mid-loop compression, the token cost per call is lower.

---

## Phase 13B — Local Model Upgrade: Gemma 4 E4B

**Goal:** Replace Nemotron Nano 4B with Gemma 4 E4B for all local AI tasks.

### Why Gemma 4 E4B

| | Nemotron Nano 4B | Gemma 4 E4B |
|---|---|---|
| Context window | 4K | **128K** |
| Tool calling | None | **Native** |
| Thinking mode | None | **Configurable** |
| Code benchmarks | Basic | **52% LiveCodeBench** |
| Multimodal | No | **Text + Image + Audio** |
| VRAM on RTX 4060 | ~5 GB | **~5 GB (BF16)** |
| License | Custom | **Apache 2.0** |

### Hardware Fit (RTX 4060 Laptop, 8GB VRAM)

- BF16 full precision: ~5 GB — comfortable
- Q8 quantized: ~3.5 GB — leaves room for other GPU work
- Q4_K_M: ~2.4 GB — maximum headroom

### Changes

1. Install via Ollama: `ollama pull gemma4:e4b`
2. Update `policy.json`:
   - `memory_model`: `"gemma4:e4b"` (was `"nemotron-3-nano:4b"`)
   - `memory_base_url`: stays `"http://localhost:11434/v1"` (same Ollama endpoint)
3. Update `backend/memory/llm.py` if any model-specific prompt formatting exists
4. Test memory pipeline (classify, compress, promote) with new model
5. Validate VRAM usage stays under 6 GB

### Fallback

If Gemma 4 E4B has issues, keep Nemotron as fallback. Ollama can run both (not simultaneously on 8GB).

---

## Phase 13C — Live Repo Knowledge Files

**Goal:** Auto-generate structured knowledge files from the codebase so the AI starts every request with pre-computed understanding.

### Generated Files (stored in `~/.ap/memory/code/`)

| File | Contents | Update trigger |
|------|----------|---------------|
| `repo_overview.md` | Architecture summary, subsystems, entry points, tech stack | On startup + git commit |
| `module_map.json` | Module → dependencies, exports, responsibility (1-line) | On file change in module |
| `symbol_map.json` | Key functions/classes → file, line, signature, docstring | On file change |
| `recent_changes.md` | Last 10 changed files, what changed, risk notes | On git commit |

### How It Works

1. **Tree-sitter** extracts structure (AST, imports, exports, function signatures)
2. **Gemma 4 E4B** interprets structure into human-readable summaries
3. Files are written to `~/.ap/memory/code/` alongside existing memory tiers
4. Only changed files are reprocessed (delta updates, not full re-index)

### Architecture Rule

Structure comes from **tools** (tree-sitter, git, file index). AI only **interprets**. Never trust AI for structural facts — it summarizes what tools report.

---

## Phase 13D — Change Detection

**Goal:** Automatically re-index and update knowledge files when code changes.

### Mechanism

- **Git post-commit hook**: triggers re-index of changed files
- **File watcher (watchdog)**: optional, for uncommitted changes during development
- **Startup check**: compare file mtimes against last index timestamp

### Scope

- Only reprocess files that changed since last index
- Only re-summarize modules whose files changed
- Full re-index on first run or when forced

---

## Phase 13E — Smart Context Selection

**Goal:** The prompt builder automatically includes relevant code knowledge based on the user's question.

### How It Works

1. User asks about "the executor" → prompt builder checks `module_map.json`
2. Finds executor module summary, key files, dependencies
3. Injects as additional system context alongside memory (M)
4. Agent loop starts with structure already known — fewer discovery tool calls needed

### Integration Points

- `backend/brain.py` → `_run_pipeline` injects code context into `FormulaContext`
- `backend/executor.py` → `_build_messages_with_turns` includes code context in system message
- `backend/code_awareness.py` → new function `get_relevant_context(query)` that searches knowledge files

---

## Implementation Order

| Phase | What | Priority | Depends on |
|-------|------|----------|------------|
| **13A** | Token budget + mid-loop compression | **Do now** | Nothing |
| **13B** | Gemma 4 E4B local model swap | Next | Ollama pull |
| **13C** | Live knowledge files | After 13B | Tree-sitter + Gemma |
| **13D** | Change detection | After 13C | Knowledge files exist |
| **13E** | Smart context selection | After 13C | Knowledge files exist |

## What We Are NOT Adding

- **Sourcegraph / OpenGrok** — overkill for 195 files, tree-sitter covers this
- **Neo4j / vector DB** — JSON dependency graph is sufficient at this scale
- **DeepSeek Code Search** — fuzzy matching + tree-sitter already works
- **Livegrep / Comby** — filesystem MCP `search_files` already does regex search
- **Multiple simultaneous GPU models** — 8GB VRAM, one model at a time
