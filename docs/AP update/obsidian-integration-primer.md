# Obsidian + AP — primer (how it fits, how to extend it)

> For: developers who do not use Obsidian daily yet.  
> **Separation rule:** Obsidian integration is **not** the same as **Project folder / attachments**. The sidebar “Project folder” is for uploads and project-scoped files; Obsidian is a **markdown vault on disk** that AP can read/write via **tools + policy**, when enabled.

---

## What Obsidian actually is (for this codebase)

1. **Obsidian (the app)** is a Markdown editor that opens a **folder** on your machine as a “vault.” Notes are `.md` files; links are `[[wikilinks]]`; plugins add behavior.
2. **AP does not embed Obsidian.** AP treats the vault as **files under a root path** configured in **`backend/policy.json`** under the `"obsidian"` key (`vault_path`, folder names for daily notes, tasks, inbox, etc.).
3. **Anything AP writes** appears in the vault as normal files. You can open the same folder in Obsidian to browse or edit by hand.

So: **Obsidian = optional human UI**; **AP = automation** over the same tree.

---

## How AP uses the vault today

| Layer | Role |
|--------|------|
| **`policy.json` → `"obsidian"`** | `vault_path`, `daily_folder`, `tasks_folder`, `notes_folder`, `inbox_folder`, templates, etc. Tools read this at runtime (see `tools/obsidian/vault.py` → `_get_config()`). |
| **`tools/obsidian/*`** | Registered capabilities: tasks, lists, notes, calendar helpers, vault listing/search, daily notes. Listed in `tool_registry.json` with `obsidian.*` capability names. |
| **Executor** | Write-sensitive flows can require a **session grant** (`grant_obsidian_session`, `has_obsidian_session_grant` in `executor.py`). The UI/backend can call `POST /obsidian/grant-session` after the user confirms. |
| **REST (read-only helpers)** | `main.py` exposes routes such as `/obsidian/today`, `/obsidian/lists/{name}`, `/obsidian/calendar`, `/obsidian/inbox` for lightweight reads without going through the full agent loop. |

**Governance:** Keep vault paths and behavior in **policy**, not hardcoded in Python (workspace rules).

---

## Lessons — implementing Obsidian so it helps this project

1. **Pick one vault path and keep it stable.** Set `obsidian.vault_path` in `backend/policy.json` (or a profile override) to the folder Obsidian opens as the vault. Relative paths in tools are resolved under that root.
2. **Use the existing tool modules** before adding new surface area. New Obsidian features usually mean: new `@register_tool` in `tools/obsidian/`, new entry in `tool_registry.json`, optional prompt/decision hints — not new ad-hoc filesystem code elsewhere.
3. **Respect session grants for writes.** If a tool mutates the vault, ensure the executor/policy path matches how other destructive tools are gated; use `grant_obsidian_session` when the product should require explicit user approval.
4. **Do not merge “attachments” into Obsidian unless you design it.** If you later want a link between **Project folder** files and vault notes, add an explicit mapping (e.g. logical key → relative vault path) in the attachments design — do not silently duplicate blobs into the vault.
5. **Test with the vault closed.** AP only needs the filesystem; Obsidian can be closed. Test with Obsidian open if you care about file locking on some OSes.

---

## Checklist for a new Obsidian feature

- [ ] Add or extend keys under `"obsidian"` in `policy.json` (with `provisional` / `reason` if new governance).
- [ ] Implement in `backend/tools/obsidian/<area>.py` using `_vault()` / `_get_config()` patterns.
- [ ] Register in `tool_registry.json` with a clear `capability` string.
- [ ] If the capability should be project-scoped or tool-scoped, align with **tool scope** / constraint rules like any other capability.
- [ ] Document the user-facing behavior in one short paragraph under `docs/AP update/` if behavior is non-obvious.

---

## Related docs

- Project files / uploads: `docs/AP update/project-folder-ui-and-attachments-plan.md` (separate from Obsidian).
