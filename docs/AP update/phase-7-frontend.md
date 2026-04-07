# AP Phase 7 — Frontend UI

> Status: NOT STARTED
> Created: 2026-04-04
> Goal: Build a clean, professional working UI for AP — web-first, desktop-ready

---

## Stack

- React 18 + TypeScript (strict)
- Vite (build + dev server)
- Tailwind CSS + shadcn/ui
- Desktop target: Tauri (Phase 7D)

## Architecture

```
project root/
├── backend/          ← existing FastAPI backend (unchanged)
├── frontend/         ← new React app
│   ├── src/
│   │   ├── main.tsx
│   │   ├── App.tsx
│   │   ├── index.css
│   │   ├── lib/
│   │   │   ├── utils.ts       (cn helper, formatting)
│   │   │   └── api.ts         (typed fetch wrapper → backend)
│   │   ├── components/
│   │   │   ├── ui/            (shadcn primitives)
│   │   │   ├── Layout.tsx     (app shell: sidebar + main)
│   │   │   ├── Sidebar.tsx    (projects, sessions, new chat)
│   │   │   ├── Chat.tsx       (message thread)
│   │   │   ├── ChatInput.tsx  (textarea + send)
│   │   │   ├── Message.tsx    (single message row)
│   │   │   ├── ActivityLog.tsx (collapsible pipeline step log per message)
│   │   │   ├── CodePreview.tsx (inline code/file preview block)
│   │   │   └── PipelinePanel.tsx (trace inspector, togglable)
│   │   ├── hooks/
│   │   │   ├── useChat.ts     (send, receive, thread state)
│   │   │   └── useProjects.ts (project + session fetching)
│   │   └── types/
│   │       └── api.ts         (mirrors backend schemas.py)
│   ├── .env                   (VITE_API_URL=http://localhost:8000)
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── components.json        (shadcn config)
└── docs/
```

## Backend endpoints the UI consumes

| Action | Endpoint | Returns |
|---|---|---|
| Send message (simple) | `POST /ask` | `ExecutionResult` |
| Send message (full trace) | `POST /process` | `PipelineTrace` |
| Health check | `GET /health` | `{ status }` |
| List capabilities | `GET /capabilities` | `{ available: [] }` |
| List projects | `GET /projects` | `{ projects: [] }` |
| List sessions | `GET /projects/{name}/sessions` | `{ sessions: [] }` |
| Load chat history | `GET /projects/{name}/sessions/{sid}/history` | `{ entries: [] }` |
| List supervisor plans | `GET /supervisor/plans` | `{ plans: [] }` |
| Get plan detail | `GET /supervisor/plans/{id}` | `ExecutionPlan` |
| Approve plan | `POST /supervisor/plans/{id}/approve` | `{ plan }` |
| Execute plan | `POST /supervisor/plans/{id}/execute` | `SupervisorTrace` |
| Stream plan progress | `GET /supervisor/plans/{id}/stream` | SSE events |

---

## Development schedule

> Priority order: information and visibility first, then convenience features.
> Design is clean and professional from day one — no debug-mode ugliness.

### Phase 7A — Chat Loop + Pipeline Visibility (build first)

Working chat with full pipeline transparency. See what AP is doing on every request.

**Scaffold:**
1. **Vite + React + TS project** — `npm create vite@latest`, configure
2. **Tailwind CSS** — install, configure, base styles
3. **shadcn/ui** — init, add Button, ScrollArea, Textarea, Collapsible
4. **API layer** — `src/lib/api.ts` with typed `postProcess()`, `getHealth()`
5. **Types** — `src/types/api.ts` mirroring `schemas.py`

**Core components (information-first):**
6. **Layout shell** — simple two-column: sidebar placeholder + main chat area
7. **Chat + ChatInput** — message thread, auto-scroll, send on Enter
8. **Message** — user vs AP styling, basic markdown rendering
9. **ActivityLog** — collapsible pipeline step log below each AP message (built-in from day one)
10. **useChat hook** — manages thread state, sends to `/process`, stores trace per message

**Result:** Working conversation loop. Every response shows what AP decided, why, what tools ran, verification result, and timing — all in a clean collapsible panel.

#### ActivityLog spec

Collapsible log below each AP response. Clean design, `text-xs`, muted color.

**Collapsed (default after response arrives):**
```
▸ tool · web.search · 0.92 · 2.4s
```

**Expanded (click to open, or auto-open while waiting):**
```
▾ tool · web.search · 0.92 · 2.4s
  Memory: retrieved 3 fragments
  Decision: TOOL (0.92) — needs current external data
  Capability: web.search
  Constraint: allowed
  Tool: web.search → "React 19 latest features 2026"
  MCP: exa → 4 results
  Verification: passed (0.91)
  Timing: retrieval 0.3s · decision 0.8s · tool 1.1s · verify 0.2s
```

**Data source:** All fields from `PipelineTrace` returned by `POST /process`:
- `trace.decision` — mode, confidence, reason, preferred_capability
- `trace.constraint` — allowed, reason, content_safety_flag, unresolved
- `trace.execution` — mode_used, capability_used, success, metadata
- `trace.verification` — passed, quality_score, issues
- `trace.timing_ms` — per-stage wall-clock timing

**Supervisor plans** show subtask progress in the same style:
```
▾ plan · 6 steps · "Set up React project"
  Step 1/6: llm → decompose — passed ✓
  Step 2/6: terminal → npm create vite — passed ✓
  Step 3/6: filesystem → write configs — running...
  Step 4/6: terminal → npm install — pending
```

### Phase 7B — Sessions + Code Preview (usability layer)

Navigate conversations. Render code nicely.

1. **useProjects hook** — fetch projects and sessions from backend
2. **Sidebar** — project selector, session list, new session button
3. **Session loading** — click session → load history
4. **Session creation** — new session generates UUID, becomes active
5. **CodePreview component** — syntax-highlighted code blocks in AP responses
   - Filename header when available
   - Collapsible (>15 lines → show first ~8, click to expand)
   - Copy button, subtle `bg-muted/50` background, monospace font
   - Replaces plain `<pre>` blocks in markdown rendering
   - Markdown files: rendered view with raw source toggle

**Result:** Multiple conversations, history, and clean code display.

### Phase 7C — Supervisor UI + Project Tools (power features)

Advanced visibility and workspace tools.

1. **PipelinePanel** — right-side detail panel, toggled from header
2. **Full trace display** — collapsible sections per pipeline stage
3. **Supervisor plans list** — plans from `/supervisor/plans`
4. **Plan detail** — subtasks, status badges, dependencies
5. **Plan actions** — Approve, Execute, SSE progress streaming
6. **Project folder viewer** — file tree of the active project directory
7. **Code schematic viewer** — high-level code structure visualization

**Result:** Full mission control. Pipeline deep-dive, supervisor management, project awareness.

### Phase 7D — Desktop Wrapper (Tauri)

Wrap the web UI in a native desktop window.

1. **Tauri init** — add Tauri to the frontend project
2. **Sidecar config** — Tauri auto-starts the Python backend as a sidecar process
3. **Native window** — title bar, system tray icon, window management
4. **Build config** — produce `.deb` / `.AppImage` for Linux
5. **Auto-start backend** — on app launch, start uvicorn, wait for health check, then load UI
6. **Graceful shutdown** — on window close, stop the backend process

**Result:** Double-click an app icon → AP launches as a desktop app.

---

## Design reference

The UI follows the rules in `.cursor/rules/ap-frontend-ui.mdc`. Key principles:

- **No boxes-in-boxes.** Grouping by spacing and typography first.
- **Minimal chrome.** Sidebar is a flat list, not a card grid. Messages are rows, not cards.
- **Compact but readable.** `gap-2`/`gap-3`, `p-3`/`p-4`. No oversized padding.
- **Calm tone.** Neutral grays, single accent color, no gradients or decorative effects.
- **Professional feel.** Like Linear or Notion — a working tool, not a toy.

### Screen layout (Phase 7A target)

```
┌──────────────────────────────────────────────────────────┐
│  AP                                            [⚙] [≡]  │  ← minimal header
├────────────┬─────────────────────────────────────────────┤
│            │                                             │
│  Projects  │  Messages                                   │
│  Sessions  │                                             │
│            │  ┄ user message                             │
│  ────────  │  ┄ AP response                              │
│  > new     │    ▸ tool · web.search · 0.92 · 2.4s       │  ← activity log
│            │  ┄ user message                             │
│            │  ┄ AP response                              │
│            │    ─ src/lib/api.ts                          │  ← code preview
│            │    const API = import.meta...                │
│            │    ┄┄┄ 24 more lines ┄┄┄           [Copy]  │
│            │    ▸ direct · 0.95 · 0.8s                   │  ← activity log
│            │                                             │
│            ├─────────────────────────────────────────────┤
│            │  [message input area                    ⏎]  │
└────────────┴─────────────────────────────────────────────┘
```

- Sidebar: ~220px, plain background, no border (or single subtle divider)
- Main area: flex-grow, messages scroll, input pinned to bottom
- Header: one line, app name left, utility icons right
- No nested panels. No cards. Messages are text rows with spacing.

### With pipeline panel open (Phase 7C)

```
┌────────────────────────────────────────────────────────────────────┐
│  AP                                                    [⚙] [≡]   │
├────────────┬──────────────────────────────┬───────────────────────┤
│            │                              │ Pipeline              │
│  Sessions  │  Messages                    │ ▸ Decision            │
│            │                              │ ▸ Constraint          │
│            │  ┄ user                      │ ▸ Execution           │
│            │  ┄ AP response               │ ▸ Verification        │
│            │                              │ ▸ Timing: 340ms       │
│            ├──────────────────────────────┤                       │
│            │  [input                  ⏎]  │                       │
└────────────┴──────────────────────────────┴───────────────────────┘
```

---

## What is NOT in scope for Phase 7

- User authentication UI (backend handles API key via header)
- Settings page (policy.json is the config, no UI editor yet)
- Mobile responsive layout (desktop-first, Tauri target)
- Streaming chat responses (backend doesn't have chat SSE yet — only supervisor SSE)
- File upload or attachment UI
- Theme customization beyond light/dark

These can be added as Phase 8+ items after the working UI exists.

---

## Dependencies on backend

The frontend requires no backend changes for Phase 7A–7C. All endpoints already exist.

Phase 7D (Tauri) requires:
- A startup script or command to launch `uvicorn main:app` from the backend directory
- Health check polling before loading the UI

---

## Desktop-readiness checklist (follow from day one)

- [ ] All API calls use `VITE_API_URL` env var, never hardcoded URLs
- [ ] No `window.alert()`, `window.confirm()`, or browser notification API
- [ ] No `localStorage` for critical state (use it for preferences only)
- [ ] UI works at fixed desktop viewport, no mobile breakpoints needed
- [ ] No CORS issues when served from Tauri's `tauri://` protocol (backend CORS already allows `*`)
