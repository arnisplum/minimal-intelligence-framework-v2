# AP Phase 12 — Project Context Briefs & Per-Project Tool Scopes

> Status: PLANNING  
> Created: 2026-04-05  
> Goal: Give each AP **chat project** a clear mission and memory boundary, and (later) **scope tools** so sensitive domains (e.g. taxi business) cannot read the AP source tree or invoke irrelevant capabilities.

---

## Problem Statement

Today, **who Arnis is** lives globally in `backend/prompts/user_profile.md`, and **what this conversation is for** is only weakly separated: per-project `main.md` is already retrieved as **“Project Context”**, but there is no documented convention, no dedicated brief file, and **no project-level tool policy**. A “personal assistant” project and an “AP OS maintenance” project share the same global capabilities and the same code-awareness paths unless the user manually avoids certain requests.

You want:

1. **Project-specific context** — AP OS vs Arnis Personal vs separate businesses, each with explicit purpose, tone, and boundaries.  
2. **Future UI** — Turn tools **on/off per project** (e.g. disable codebase / Treesitter / file reads that could reach AP internals for a taxi or client project).

---

## Design Principles (Do Not Break AP Architecture)

- **Governance stays in policy** — Global defaults remain in `policy.json`. Per-project overrides are an **intersection** or **stricter mask** on top of global rules, not a second hidden policy engine in Python scattered across modules.  
- **Three-layer separation** — Decision still chooses intent; **Constraint** is the right layer to apply “this project may not use capability X” (today constraint reads global policy; extension: pass `project_id` and load project tool mask, then compute effective `allowed_capabilities`).  
- **Executor** does not guess — If a capability is disallowed for the project, executor applies existing fallbacks (`on_unavailable_capability`, etc.) rather than substituting another tool silently.  
- **M vs system prompts** — Domain “what we’re doing here” belongs primarily in **retrieved static context** (memory / project files), not in duplicating global `user_profile.md`. Global profile = stable facts about the human; project brief = mission and boundaries for this workspace.

---

## Current Architecture (What Exists)

| Piece | Location | Role |
|--------|-----------|------|
| Global identity | `prompts/core_identity.md` + `prompts/user_profile.md` → `PolicyPrompts.identity` | Same on every call. |
| Per-project memory dir | `memory/mem_config.py` → `project_dir(name)` | Sessions, `main.md`, history, attachments, etc. |
| Project context in **M** | `memory/retrieval/retriever.py` — section **“Project Context”** from `get_main()` → `main.md` | Already injected into static context when that project is active. |
| Policy profiles | `AP_POLICY_PROFILE` + `policy.{profile}.json` | Deployment / offline / local **policy merge** — orthogonal to “which chat project”. |
| Capabilities | `policy.json` → `capabilities` | Global enable + permissions; not keyed by project today. |
| Code / repo tools | e.g. `treesitter_mcp_project_dir`, code awareness paths | Typically **one** configured workspace; not per chat project. |

---

## Phase 12A — Project Context Briefs (Low or No Code)

### What

Define a **canonical brief** for each AP project (name: `ap-os`, `arnis-personal`, `business-taxi`, …).

### How (v1)

- Use existing **`main.md`** inside each project’s memory folder as the **single source of truth** for “what this project is”, **or** introduce a dedicated file (e.g. `project_brief.md`) in a later sub-phase if `main.md` is too noisy with scratch notes.

### Suggested template (copy into each project’s `main.md` top)

1. **Purpose** — One short paragraph.  
2. **Non-goals** — What this chat must not optimize for.  
3. **Tone & working style** — e.g. terse vs exploratory; code-first vs life-admin.  
4. **Stable domain facts** — Only what belongs in this domain (no secrets that shouldn’t live on disk).  
5. **Integrations** — “Here we care about calendar/email vs repo vs neither.”

### Deliverables

- This phase doc + optional `docs/` snippet or `templates/project_brief.template.md` (small, copy-paste).  
- **No requirement** to change retrieval yet if `main.md` is enough.

### Success criteria

- Switching project in the UI clearly changes **Project Context** in traces without editing global prompts.

---

## Phase 12B — Optional `project_brief.md` (Backend)

### When

If `main.md` mixes long-running notes with the stable “mission” paragraph and pollutes context or burns retrieval budget.

### What

- Add `project_brief.md` (name TBD) next to `main.md`.  
- Extend `memory/storage/project.py` with `get_project_brief` / `set_project_brief`.  
- Extend `retrieve_split()` to include a high-priority section **before** or **instead of** duplicating content from `main.md` (product decision: **brief first**, then `main.md` truncated, or brief only if present).

### Success criteria

- Brief is always included within a fixed character budget (configurable in `policy.json` under `retrieval` if needed).

---

## Phase 12C — Per-Project Tool Allowlist / Denylist (Backend + Policy)

### What

A **project-scoped capability mask**:

- **Denylist** — Capabilities that are **off** for this project even if globally enabled (e.g. `code.read`, Treesitter, paths under AP repo).  
- **Optional allowlist mode** — Stricter: only listed capabilities work (good for minimal “taxi CRM chat” projects).

### Where it should live

- **Storage**: Per-project JSON or YAML beside memory files, e.g. `project_dir(name) / tool_scope.json`, or fields inside a small `project_meta.json`.  
- **Application point**: **Constraint layer** — After global `allowed_capabilities` is computed, intersect with project mask. Reasons should be explicit (`reason`: “disabled for this project”).  
- **Path rules**: For “cannot read AP source”, define either:  
  - capability-level blocks for code/MCP tools, and/or  
  - **path prefix denylist** checked when a tool resolves file paths (executor or tool router), so generic `read_file` cannot escape the project’s allowed roots.

### Relation to global policy

- Project cannot **grant** capabilities that global policy blocks.  
- Project **can only restrict** further (subset of globally possible capabilities).

### Success criteria

- With project `business-taxi`, a decision that wants codebase search hits constraint → blocked or fallback, with a clear user-visible reason.  
- AP OS project retains full tool set (subject to global policy + Agent Mode).

---

## Phase 12D — UI: Project Settings (Tools & Scope)

### What

- Project picker / settings panel:  
  - List capabilities (grouped by family) with toggles **stored per project**.  
  - Presets: e.g. **“Personal”**, **“AP development”**, **“Business — locked down”** (no code, no AP tree).  
- Optional: show **effective** capabilities (global ∩ project) so users see why something is off.

### API

- `GET/PATCH /projects/{name}/tool-scope` (or merge into existing `project_info` / metadata endpoints).  
- Frontend persists to backend; backend validates against known capability keys from policy.

### Success criteria

- User can configure taxi project once; all sessions in that project inherit scope without editing `policy.json`.

---

## Security & Privacy Notes

- **Secrets** — Briefs and scopes are on disk under `~/.ap/memory/...`; treat disk as sensitive for personal/business machines.  
- **Denylist is not optional for high-risk separation** — For true client isolation, combine tool scope with **separate OS user or container** in the future; Phase 12C is **logical** isolation inside one AP install.  
- **Code root** — Document that `treesitter_mcp_project_dir` (or equivalent) should point at **non-AP** roots for locked-down projects, or code tools must be disabled for that project — both may be needed.

---

## Open Questions

1. **Allowlist vs denylist default** — Default “all globally allowed” + denylist is simpler; allowlist-first is safer for new businesses.  
2. **Single vs multiple code roots** — Does each project get its own optional `code_root`, or only global MCP root + project tool off?  
3. **Naming** — `project_brief.md` vs `CONTEXT.md` vs keep `main.md` only.

---

## References

- Retrieval: `backend/memory/retrieval/retriever.py` (sections **Personal Context**, **Project Context**).  
- Project storage: `backend/memory/storage/project.py`, `backend/memory/mem_config.py`.  
- Prompts: `backend/policy_loader.py` (`PolicyPrompts.identity`).  
- Pipeline: `backend/brain.py`, `backend/constraint.py`, `backend/policy.json` (`capabilities`, `permissions`).  
- Related phases: Phase 8 (agent loop), Phase 9 (Obsidian), policy profiles (Phase 3 / `AP_POLICY_PROFILE`).

---

## Suggested Implementation Order

1. **12A** — Adopt `main.md` templates; create real projects in UI for `ap-os`, `arnis-personal`, businesses.  
2. **12C** — Backend tool scope + constraint intersection (highest value for “taxi can’t read AP”).  
3. **12D** — UI for toggles and presets.  
4. **12B** — Only if `main.md` proves overloaded.
