# Plan — Tools tab (right panel), per-project tool scope, infra status

> Status: PLAN  
> Created: 2026-04-06  
> Depends on: [phase-12-project-context-tool-scopes.md](./phase-12-project-context-tool-scopes.md) (architecture for per-project tool mask)

---

## Goals

1. **Right panel — “Tools” tab** (after **Vault**): single place to see and manage tooling for the **currently selected project**.
2. **Main area:** List all **capabilities** from the live registry (`tool_registry.json` + registered callables), **on by default**, user can turn **off** per capability **per project** (denylist model).
3. **Sub-area (compact):** **Infrastructure / dependencies** — green = reachable or running, grey/off = not — e.g. AP API, Ollama (when policy uses local URLs), MCP servers connected at startup, Discord bridge (host process or heartbeat — TBD).
4. **Enforcement:** Disabled-for-project tools must not appear in agent tool schemas and must be **blocked in constraint** (or equivalent) for TOOL mode, with clear user-visible reason — same rules as Phase **12C**.

Non-goals for v1:

- Starting/stopping processes from the UI (optional **v2** behind `AP_ALLOW_PROCESS_CONTROL` + policy allowlist; until then, show **copy-paste commands** in the infra strip).
- Per-session tool masks (project scope is enough).
- Allowlist-only “minimal project” presets (optional follow-up; denylist + presets can come later).

---

## Architecture alignment (do not break)

- **Phase 12C** — Project-scoped **denylist** stored under `project_dir(name)` (e.g. `tool_scope.json` with `disabled_capabilities: string[]`).
- **Constraint layer** — After global `allowed_capabilities`, **intersect** with project mask: project cannot widen beyond global policy.
- **Executor** — No silent substitution; existing fallbacks when capability unavailable.
- **Global catalog** — `tool_registry.json` remains source of which tools exist and global `enabled`; project file only **further restricts**.

See Phase 12 doc for security notes (logical isolation, not a substitute for separate OS users for untrusted clients).

---

## Implementation phases

### Phase A — Backend: project tool scope (12C core)

| Step | Work |
|------|------|
| A1 | Define schema for `tool_scope.json` in each project dir: e.g. `{ "disabled_capabilities": ["code.read", ...] }`, version field optional. |
| A2 | Add `memory/storage/project.py` (or dedicated `tool_scope.py`) helpers: `load_tool_scope(project)`, `save_tool_scope(project, data)`, validate names against `available_capabilities()` or registry keys. |
| A3 | **`GET /projects/{name}/tool-scope`** — returns `{ disabled_capabilities, available_registry: [...], effective_allowed_preview }` for UI. |
| A4 | **`PATCH /projects/{name}/tool-scope`** — body `{ disabled_capabilities }`; reject unknown capability strings; 404 if project missing. |
| A5 | Wire **constraint** (and **agent loop** tool schema builder) to load project scope from `TaskRequest.project` and **filter** capabilities consistently with `openai_tool_schemas` / executor checks. |
| A6 | Tests: project with `filesystem.write` disabled → TOOL/agent path cannot use it; global registry still has the tool for other projects. |

**Order:** A1–A4 can ship read/write API first; **A5 is required before the UI toggles have real effect.**

### Phase B — Backend: infra status for Tools sub-panel

| Step | Work |
|------|------|
| B1 | **`GET /infra/status`** (name TBD) — read-only JSON: `ap: ok`, `mcp_connected: string[]`, optional `mcp_expected` from env. |
| B2 | **Ollama / local LLM** — Reuse logic similar to `_check_local_llm` in `main.py`: for each localhost base from `PolicyLLM` (classifier / memory / llm), `GET {base}/api/tags` (normalize URL), return `{ url, ok, models?: string[] }`. |
| B3 | **Discord bridge** — v1: `unknown` or **process check** (`pgrep -f discord-bridge/bot.py` or config path) documented as dev-machine heuristic; v2: optional heartbeat file or localhost ping if bridge gains a health endpoint. |
| B4 | No secrets in response (no tokens, no env values). |

### Phase C — Frontend: Right panel “Tools” tab

| Step | Work |
|------|------|
| C1 | Extend `RightPanel.tsx`: tab **Tools** after **Vault**; new `ToolsPanel.tsx`. |
| C2 | **Layout:** scrollable capability list with Switch/toggle; bottom or collapsible **Infra** strip (badges: Running / Off / Unknown). |
| C3 | On load: `GET /projects/{currentProject}/tool-scope` + `GET /infra/status`; refresh button for infra. |
| C4 | Toggle: optimistic UI + `PATCH` tool-scope; handle errors (revert + toast). |
| C5 | Show **effective** state: if global registry has `enabled: false`, show tool as off and disabled toggle with tooltip “Globally disabled in registry”. |
| C6 | `api.ts` — `getToolScope`, `patchToolScope`, `getInfraStatus`. |

### Phase D — Polish & docs

| Step | Work |
|------|------|
| D1 | Update `discord-bridge/README.md` or Phase 11 doc: point to Tools tab for status + start commands. |
| D2 | Short note in `frontend/README.md` for the new tab. |
| D3 | Optional: presets (“Lock down — disable code.*”) as Phase 12D follow-up. |

---

## Suggested file touch list (when implementing)

| Area | Files (expected) |
|------|-------------------|
| Storage | `backend/memory/storage/project.py` or new `tool_scope.py` |
| API | `backend/main.py` |
| Pipeline | `backend/constraint.py`, `backend/agent_loop.py`, possibly `backend/executor.py` / `tool_router.py` |
| Infra | `backend/main.py` or new `backend/infra_status.py` |
| Frontend | `RightPanel.tsx`, new `ToolsPanel.tsx`, `frontend/src/lib/api.ts`, types if needed |

---

## Success criteria (definition of done)

- [ ] Selecting project A vs B in the UI shows **different** saved tool toggles.  
- [ ] With a capability disabled for the project, **agent loop** does not offer that tool; **TOOL** requests for it are constrained/blocked with a clear reason.  
- [ ] Infra strip shows MCP connection state and local LLM reachability when configured.  
- [ ] Discord shows at least **running / not detected / unknown** without exposing secrets.

---

## Open decisions

1. **Filename** for scope: `tool_scope.json` vs `project_meta.json` — prefer single-purpose `tool_scope.json` for clarity.  
2. **Discord detection** — ship **unknown** first vs **pgrep** on Linux/macOS only.  
3. **Grouped UI** — group capabilities by prefix (`code.*`, `filesystem.*`) for readability.

---

## References

- Registry: `backend/tool_router.py`, `backend/tool_registry.json`  
- Phase 12: per-project mask, constraint intersection, UI presets  
- Discord: `discord-bridge/bot.py`, `docs/AP update/phase-11-discord-bridge.md`  
- MCP: `backend/mcp_client.py` (`connected_servers()`)
