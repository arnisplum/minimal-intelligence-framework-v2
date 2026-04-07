# Project Folder (sidebar) + attachments — UI & architecture plan

> Status: **PLANNING** (layout decisions locked — see **Locked decisions**)  
> Created: 2026-04-07  
> Related: attachment brainstorm (logical IDs, storage adapter, SQLite → cloud), `memory/mem_config.py` (`project_dir`)  
> Obsidian (separate system): `docs/AP update/obsidian-integration-primer.md`

---

## Locked decisions (2026-04)

| Topic | Choice |
|--------|--------|
| **Sidebar order** | **Project** → **Sessions** → **Project folder** (top to bottom). |
| **Vertical resize** | Two draggable bars between those three blocks; relative sizes persisted as `ap.sidebar.sectionFlex` in `localStorage` (flex weights). |
| **Horizontal resize** | Sidebar vs chat: existing drag handle in `Layout.tsx`, `ap.sidebar.widthPx`. |
| **List filter** | UI toggle **All project** and **This session** (both modes; default **All project**). Wired to API when attachments land. |
| **Global sidebar bucket** | **No** for v1 — only per-project folder. |
| **Obsidian** | **Separate** from the project-folder / attachments pipeline. No duplication into the vault required for v1. See primer doc. |
| **Upload limits (v1)** | **No hard cap** for now; optional **compression / downscale** for very large images or video in a later iteration. |
| **Storage** | **Local FS + metadata DB (e.g. SQLite) first**; **Supabase** or another backend/UI layer later via storage adapter + logical keys. |

---

## What we want

1. **Every chat project** in the left sidebar gets a visible **Project Folder** area — the place where “this project’s files” live in the UI (uploads, PDFs, images, snippets, etc.).
2. **Backend later:** files stored under a stable layout + **indexed** (metadata DB first, vectors when needed) so AP can retrieve relevant attachments for the task. Physical paths stay behind a **storage adapter** (local FS now, S3/GCS later).
3. **Session linkage:** when a file is attached from chat, it should be associated with the **current session** as well as the **project** (for context and search filters).

This document describes the **sidebar UI** shape and open questions. Implementation can be phased: **spec + API + UI shell**, then uploads, then indexing/search.

---

## Sidebar layout (implemented shell + target)

Order in the left column (**top → bottom**):

| Block | Content |
|--------|--------|
| **Project** | Dropdown + new/delete project |
| *(resize)* | Horizontal drag handle (`SidebarHorizontalHandle`) |
| **Sessions** | Header + scrollable session list |
| *(resize)* | Second handle |
| **Project folder** | Collapsible panel; **All project** / **This session** toggle (UI only until API exists) |

- **Contents (v1 UI, partial):** description + filter toggle + empty state. **Upload**, list, and type filters come with phase B/C.
- **Later:** thumbnails, open/download, delete with confirm, message bubble links (“attached to this turn”).

**Why project-scoped:** Switching project switches sessions and folder contents. No global drive in the sidebar for v1.

---

## Data model (reminder — aligns with earlier brainstorm)

- **`attachment_id`:** UUID (primary logical id).
- **`project_id`:** same string as AP project name (must match `project_dir` naming).
- **`session_id`:** optional; set when upload/attach happened in a chat session.
- **`logical_key`:** stable relative key, e.g. `projects/{project}/sessions/{session}/docs/foo.pdf` — **not** an absolute host path in app logic.
- **`storage_backend`:** `local` | `s3` | … (future).
- **Metadata:** `mime`, `size_bytes`, `original_filename`, `content_hash`, `created_at`, optional `title` / `extracted_text_preview`.

Search/retrieval: **SQLite (or Postgres later)** for metadata + filters; **vector store** when we need semantic “find the diagram” across attachments.

---

## Implementation phases (suggested)

| Phase | Deliverable |
|--------|-------------|
| **A — Spec** | This doc + locked decisions |
| **B — Storage + API** | `attachments/` tree or `project_dir/attachments/`, `POST/GET/DELETE` list/upload, DB table(s) |
| **C — Sidebar UI** | `ProjectFolderPanel` in `Sidebar.tsx`, wired to `activeProject` (+ `sessionId` from parent) |
| **D — Chat attach** | Composer dropzone / attach button → same API with `session_id` |
| **E — Retrieval** | Inject relevant attachment summaries into **M** (retriever) under policy limits |

**Note:** “Add the UI” in the first iteration can mean a **real panel + empty/list states + upload wired to API** once B exists; or a **UI shell with mock data** if you want to iterate on layout before backend lands.

---

## Open questions (not yet locked)

- **Delete surface:** UI-only vs also tools (`attachments.delete` / policy) — decide when API exists.
- **MIME allowlist:** optional hard allowlist vs accept-all until abuse appears.
- **logical_key in API day one:** still recommended before cloud; confirm when sketching routes.

---

## Files to touch later (implementation checklist)

- `frontend/src/components/ProjectFolderPanel.tsx` — shell + filter toggle; later list/upload
- `frontend/src/components/Sidebar.tsx` — three-way vertical layout + `SidebarResizeHandles`
- `frontend/src/components/SidebarResizeHandles.tsx` — vertical separators
- `frontend/src/components/Layout.tsx` — sidebar width vs chat
- `frontend/src/lib/api.ts` — `listAttachments`, `uploadAttachment`, etc.
- `backend/main.py` (or `attachments/router.py`) — REST routes
- `backend/memory/...` or new `attachments/` package — storage + DB
- `docs/AP update/` — keep this plan updated as decisions are made

---

## Next step

Implement **phase B (storage + API)** and wire **ProjectFolderPanel** to list/upload; add retrieval into **M** under policy limits (phase E).
