# Local Agent Tools — Plan & Feature Logic (pre-development)

This document describes **what** we intend to build, **how** it behaves, and **where** it lives—so you can review and adjust before any code lands. It complements [phase-13-code-intelligence.md](./phase-13-code-intelligence.md) (broader vision) and narrows in on **Tier 1: tools + cached repo index**.

---

## 1. Purpose

| Problem | Intent |
|--------|--------|
| Model rediscovers repo layout every long task | Offer a **cached, factual snapshot** of AP’s own codebase (and same index root as Tree-sitter) |
| `self_knowledge.md` drifts after refactors | **Regenerable** artifacts under `~/.ap/memory/code/` — refresh on demand or on schedule |
| No single “where do I look?” entry point | **`code.repo_snapshot`** returns that cache in one tool call |
| Heavy full-repo LLM summarization (unbounded) | **Tier 1 = facts-heavy, LLM-light** (index + optional capped `code.metadata`) |

**Non-goals for Tier 1:** full call graphs, Neo4j, embeddings DB, automatic refresh on every user message.

---

## 2. Two-tier rollout

### Tier 1 — Tools + cache (build first)

1. New package: **`backend/local_agent_tools/`** — **all** local agent tooling for this feature lives here: index builder **and** `@register_tool` handlers (not split across `tools/`).
2. **`local_agent_tools/repo_tools.py`** (name TBD) — registers `code.repo_snapshot`, `code.refresh_index`, optional `code.subsystem_overview`.
3. **Disk layout:** `~/.ap/memory/code/` (create via `mem_config.ensure_structure()` alongside existing memory dirs).
4. **Artifacts:**
   - `repo_overview.md` — human-readable merge of backend map + memory module tree + optional key-file stats.
   - `module_map.json` — machine-readable: subsystems, roots, descriptions, file counts, optional per-file metadata samples.
5. **Registry:** new rows in `tool_registry.json` + **one explicit import** in `main.py` after `_register_tools()`: `import local_agent_tools` (see §3). The existing `pkgutil` scan only loads `backend/tools/*`; it does not see this package unless we import it.
6. **Tests:** unit tests with tmp dirs + mocked `code.metadata` where needed.

### Tier 2 — Inject into pipeline (later, after Tier 1 validated)

- Optionally prepend a **capped** excerpt of `repo_overview.md` (or instruct model to call `code.repo_snapshot` first) in **executor** / **agent** message building.
- Limits live in **`policy.json`** (max chars, enable flag) — no magic numbers scattered in code.
- **Constraint layer** stays pure Python; injection is **execution / context** only.

---

## 3. Folder & module layout (planned)

```text
backend/
  local_agent_tools/
    __init__.py           # Triggers tool registration (e.g. `from local_agent_tools import repo_tools` # noqa: F401)
    repo_index.py         # Build/write/read overview + module_map; caps; git one-liner
    repo_tools.py         # @register_tool: code.repo_snapshot, code.refresh_index, code.subsystem_overview
  tools/
    …                     # Unchanged: MCP bridges (mcp_treesitter, etc.) stay here
  memory/
    mem_config.py         # CODE_INDEX_ROOT = ~/.ap/memory/code + mkdir in ensure_structure()
```

**Why everything lives under `local_agent_tools/` (not `tools/`):**

- You asked for a **single home** for local, small AP features — keeping repo snapshot + refresh + future helpers in one package matches that.
- `backend/tools/` stays the place for **MCP-mapped** bridges (`mcp_*`); local agent helpers are a different category.

**Why we originally said `tools/local_agent_repo.py` in an earlier draft:**

- `main.py` already does `pkgutil.iter_modules(tools_package.__path__)` so new files there auto-register with zero wiring. That was convenience, not a requirement.

**Wiring cost (small):** after `_register_tools()` in `main.py`, add:

```python
import local_agent_tools  # noqa: F401 — registers local_agent_tools.repo_tools
```

and ensure `local_agent_tools/__init__.py` imports the module that defines `@register_tool` decorators so they execute at import time.

---

## 4. Storage contract

| Path | Content |
|------|---------|
| `~/.ap/memory/code/repo_overview.md` | Markdown: formula, subsystems, memory pipeline layout, file counts, optional “key files” lines |
| `~/.ap/memory/code/module_map.json` | JSON: `generated_at`, `project_root`, `subsystems[]`, `key_file_metadata[]`, optional `git_head` |

**Source of truth for paths:** `memory.mem_config.CODE_INDEX_ROOT` (or equivalent name), defaulting under `MEMORY_BASE` (`~/.ap/memory` unless `AP_MEMORY_BASE` overrides).

**Index root for walking files:** align with **`code_awareness.build_file_index`** semantics—same priority as today: `AP_CODE_ROOT` / `treesitter_mcp_project_dir` / `ap_repo_root()` so the snapshot matches what Tree-sitter and `code.read` use.

---

## 5. Tools — behavior & parameters

### 5.1 `code.repo_snapshot`

**Role:** Read-only. Return cached overview + structured map to the model without scanning the whole repo live.

| Parameter | Type | Description |
|-----------|------|-------------|
| `detail` | string | `"summary"` (default) or `"full"` |

**Behavior:**

- Load `repo_overview.md` and `module_map.json` from `CODE_INDEX_ROOT`.
- If missing or empty: return a clear message: *index not built — run `code.refresh_index`* (do **not** silently invent structure).
- **`summary`:** truncated body (e.g. first N chars of overview + short JSON stats / subsystem list) to control tokens.
- **`full`:** larger cap (still hard max, e.g. 24k–32k chars total) to avoid blowing context.

**Returns:** Standard tool shape: `{ success, result, error }` with `result` as string (markdown + optional embedded JSON block) or structured dict serialized to string—**pick one** during implementation and keep consistent for agent parsing.

**Governance:** `requires_approval: false` (read-only). Optional future: rate limit in policy if abused.

---

### 5.2 `code.refresh_index`

**Role:** Rebuild `repo_overview.md` and `module_map.json`. **Write only** under `~/.ap/memory/code/` — never modifies project source or `self_knowledge.md` automatically.

| Parameter | Type | Description |
|-----------|------|-------------|
| `max_metadata_files` | int (optional) | Hard upper bound on `code.metadata` calls (default e.g. **25**). Prevents unbounded MCP load. |

**Behavior (Tier 1 logic):**

1. Resolve project root (same as file index).
2. Call **`code_awareness.build_file_index(root)`** so `_FILE_INDEX` matches refresh.
3. **Async gather** (or sequential if needed): `map_backend_architecture()`, `map_memory_architecture()` from `code_awareness` (no LLM; uses index + subsystem table).
4. Build `module_map.json`: subsystems from `_SUBSYSTEMS` + per-root file counts + list of `key_files` already defined in `code_awareness`.
5. **Optional bounded enrichment:** up to `max_metadata_files` distinct paths from subsystem `key_files` (dedupe), each `execute_tool("code.metadata", {"path": ...})`. Skip or shorten if Tree-sitter disconnected.
6. **Optional:** `git log -1 --oneline` via subprocess in repo root (non-fatal if not a git repo).
7. Write both files; set `generated_at` ISO timestamp in JSON.

**Governance:**

- `requires_approval`: **TBD** — recommend `true` for production if we want explicit user consent for “heavy” refresh; `false` for dev-heavy workflows.
- All heavy work is **capped** by `max_metadata_files` and by max output size in snapshot.

---

### 5.3 `code.subsystem_overview` (optional third tool)

**Role:** Thin wrapper over existing **`code_awareness.summarize_subsystem(query)`** — already uses `code.metadata` on key files. Exposes “explain memory / pipeline / tools” without new logic.

| Parameter | Type | Description |
|-----------|------|-------------|
| `query` | string | Same as today: subsystem name or phrase (“memory”, “executor”, …) |

**Why:** Keeps agent from re-implementing navigation; complements static cache with **on-demand** detail.

---

## 6. Feature logic (data flow)

```mermaid
flowchart LR
  subgraph inputs [Inputs]
    FS[File tree + code_awareness index]
    TS[Tree-sitter MCP code.metadata]
    GIT[Optional git HEAD]
  end
  subgraph builder [repo_index.build]
    MAP[Subsystem map JSON]
    OVR[repo_overview.md]
  end
  subgraph disk [~/.ap/memory/code]
    F1[repo_overview.md]
    F2[module_map.json]
  end
  subgraph tools [Tools]
    SNAP[code.repo_snapshot]
    REF[code.refresh_index]
  end
  FS --> builder
  TS --> builder
  GIT --> builder
  builder --> F1
  builder --> F2
  F1 --> SNAP
  F2 --> SNAP
  REF --> builder
```

**Principle:** Structure and counts come from **code + index**; Tree-sitter adds **facts** (lines, language). **No LLM** in Tier 1 for generating the cache (avoids hallucinated file lists). LLM summarization of the whole repo remains a **later** optional phase (Phase 13C-style).

---

## 7. Policy & prompts (planned hooks)

| Item | Where |
|------|--------|
| Snapshot max chars (`summary` / `full`) | `policy.json` under a new key e.g. `repo_index` or `local_agent_tools` |
| Default `max_metadata_files` | Same |
| `refresh_index` requires_approval | `tool_registry.json` + possibly constraint rules if we treat as “system maintenance” |
| Tier 2: inject snapshot into executor | `policy.json` flag `inject_repo_snapshot: false` until enabled |

**Prompts:** One line in `self_knowledge.md` or `executor_system.md`: *“For repo layout, prefer `code.repo_snapshot` or `code.subsystem_overview` before spamming `code.read`.”* — only when Tier 2 or tool discovery needs it.

---

## 8. Testing strategy (before / after merge)

| Test | Goal |
|------|------|
| Unit: build JSON from fake `file_index` list | Deterministic `module_map` shape |
| Unit: snapshot when files missing | Correct “run refresh” message |
| Integration (optional): refresh with MCP mocked | Writes to tmp `CODE_INDEX_ROOT` |
| Manual: run `code.refresh_index` once, then `code.repo_snapshot` in UI | Smoke test |

---

## 9. Risks & caveats

| Risk | Mitigation |
|------|------------|
| Stale cache after big refactor | Document: run refresh after merges; Tier 2 hook: optional startup refresh (policy-gated) |
| Tree-sitter project dir ≠ `ap_repo_root` | Use **same root resolution** as `build_file_index` / main.py |
| `refresh_index` too heavy | Strict `max_metadata_files`; no parallel unbounded scans |
| Agent ignores snapshot | Tier 2 injection + prompt nudge |

---

## 10. Open decisions (for discussion)

1. **`code.refresh_index` approval:** require user approval in UI or always allow?
2. **Snapshot return format:** single markdown string vs. `{ overview, json }` in tool result?
3. **Tier 2:** automatic inject vs. “tool-first only” for first release?
4. **Include attached / multi-root projects:** out of scope v1; only single indexed Tree-sitter root—document clearly.

---

## 11. Implementation checklist (when you approve)

- [ ] `mem_config`: `CODE_INDEX_ROOT` + `ensure_structure()`
- [ ] `local_agent_tools/repo_index.py`: build + read helpers
- [ ] `local_agent_tools/repo_tools.py`: three `@register_tool` handlers + `__init__.py` import + `main.py` `import local_agent_tools`
- [ ] `tool_registry.json`: entries + schemas
- [ ] `policy.json`: provisional `repo_index` limits (optional but preferred)
- [ ] `tests/test_repo_index.py` (or similar)
- [ ] Short note in `phase-13-code-intelligence.md`: “Tier 1 implemented — see local-agent-tools-plan.md”

---

## Document status

**Draft for review** — no implementation committed by this file alone. Edit this plan after discussion; implementation should match the agreed sections 5–7 and 10.
