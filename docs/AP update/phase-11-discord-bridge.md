# Phase 11 — Discord bridge

Discord is a **second keyboard** into AP: same pipeline as the web UI, but **Discord-first** for daily use. The full conversation still lives in AP under **Arnis Personal** so you can open that session on the laptop when you want the archive.

---

## Feature folder (single place for debugging)

**Everything for this integration lives in `discord-bridge/`** at the repo root — not under `backend/` — so you can open one directory for code, `.env`, `requirements.txt`, and local venv while debugging.

| Path | Purpose |
|------|---------|
| `discord-bridge/bot.py` | Discord client + `POST /ask` + one reply (full or **Short:** if long) + Obsidian grant replay |
| `backend/discord_snippet.py` | Same short heuristic; `brain.py` appends **Short (Discord):** into `chat_history` for Discord-sourced requests |
| `discord-bridge/snippet.py` | Heuristic “Short:” line |
| `discord-bridge/requirements.txt` | Bridge-only Python deps |
| `discord-bridge/env.example` | Copy → `.env` (secrets; root `.gitignore` covers `.env`) |
| `discord-bridge/README.md` | Runbook and modes (DM vs channel) |

The main AP backend is unchanged; the bridge is a **sidecar process** next to `uvicorn`.

### Web UI mirror (testing)

To **auto-refresh** the chat when Discord writes to a fixed session, set Vite env vars in `frontend/.env` (see [`frontend/.env.example`](../../frontend/.env.example)) and restart `npm run dev`:

| Variable | Purpose |
|----------|---------|
| `VITE_MIRROR_SESSION_ID` | e.g. `arnis-personal-discord` — if **unset**, polling is off |
| `VITE_MIRROR_PROJECT` | Defaults to **Arnis Personal**; must match the project dropdown exactly |
| `VITE_MIRROR_POLL_MS` | Default **3000** ms; minimum **500** |

When the open project and session match these values, the app **polls** `GET .../history` on that interval (skips ticks while the tab is hidden, and while `loading` or Obsidian grant retry is in progress).

**Tradeoff:** `loadHistory` replaces messages from the API; history rows **do not include** `PipelineTrace`, so assistant bubbles lose pipeline-inspect UI after each poll. Use a **watch-only** tab for Discord testing, or disable the mirror env vars when debugging from the web UI.

---

## Workspace model (context for this phase)

Two **protected / special** projects (non-deletable, different from normal task projects):

| Project | Purpose |
|--------|---------|
| **AP OS main** | Build and service the AP system itself (framework, OS-style work). |
| **Arnis Personal** | Private hub: ideas, learning, notes, thinking about other work. Over time: **read / pull context** from other projects when useful. **Discord bridge attaches only here.** |

Other project folders (e.g. Nordstar Construction, AP Robotics) stay **task-specific** — they do not get this “personal hub + cross-project lens” treatment.

---

## Goals

- Messages from Discord are normal **`user_input`** turns: `decision → constraint → execute` (and verification when enabled).
- **Project:** `Arnis Personal` only for the bridge (must match the **exact** project directory name AP uses on disk — create or rename the project in AP first if needed).
- **Session model B:** A **fixed Discord session id** under that project — **not** merged with a random browser tab. Day-to-day you use Discord; the laptop UI is optional for reading the same session later.
- **On Discord you see** (single bot message per turn):
  - Replies **≤ `DISCORD_FULL_THRESHOLD`** chars: the **full** text.
  - Longer replies: **`**Short:** {snippet}`** only (full text still in AP / history).
- **On laptop (`chat_history`):** for `metadata.source: discord`, assistant entries include **full answer + `---` + `Short (Discord):`** line for inspection.

## Non-goals (initial slice)

- WhatsApp, Telegram, etc.
- Live voice-channel audio; voice **clips** + STT = later sub-phase.
- Public exposure of AP HTTP without auth.

---

## Resolved decisions

| Topic | Decision |
|--------|-----------|
| **Project** | `Arnis Personal` — confirm string matches folder/API when implementing. |
| **Session** | Dedicated id for all Discord traffic, e.g. `arnis-personal-discord` (exact string in bot env). |
| **Merge with browser** | **No** for v1 — Discord is its own session under Arnis Personal; same *workspace*, separate *thread*. |
| **Discord UX** | **One** message: full if short, else **Short:** only; Obsidian: type **approve** / **ok** / **yes** (bridge calls `/obsidian/grant-session` + replay). |
| **Voice** | Deferred. |

## Remaining choices (pick during implementation or v1.1)

| Topic | Options |
|--------|---------|
| **HTTP endpoint** | `/ask` (simple) vs `/process` (full trace for debugging). Recommendation: **`/process` in dev**, **`/ask` optional** for minimal prod. |
| **Snippet** | **A** heuristic (truncate / first paragraph) for v1; **B/C** policy field or second LLM call later. |
| **Agent mode** | Recommendation: **default off** for Discord; opt-in via env or command when you want write/tools. |
| **Threading** | Flat channel vs bot thread per turn — cosmetic; defer unless mobile noise is an issue. |

---

## Architecture

```mermaid
flowchart LR
  Discord[Discord_client]
  Bot[Discord_bot_process]
  AP[AP_FastAPI]
  Discord -->|user_message| Bot
  Bot -->|"POST /ask"| AP
  AP -->|full_output_and_history_with_optional_Short_line| Bot
  Bot -->|one_message_full_or_Short| Discord
```

Governance stays in **`policy.json`**; Discord-only limits (e.g. max snippet length) in **env or a small discord config file**, not hardcoded magic numbers scattered in core AP.

---

## Security and ops

- Bot token: **environment variable only**; never commit.
- Laptop on + `uvicorn` running + bot process running.
- Future tunnel: protect `/process` / `/ask` with an API key.

---

## Phase 11a — First implementation slice (**implemented** in `discord-bridge/`)

**Scope:** End-to-end loop on your laptop.

1. **Bot** (`bot.py`): listens in **one** guild channel (if `DISCORD_CHANNEL_ID` set) and/or **DMs** (if `DISCORD_ALLOW_DMS=true`).
2. **`POST /ask`** with `metadata.source: discord`, `project` / `session_id` / `agent_mode` from env.
3. **One** Discord reply: full text if ≤ `DISCORD_FULL_THRESHOLD`, else **`**Short:**`** + heuristic snippet (`SNIPPET_MAX_CHARS`).
4. **Obsidian session grant:** when AP returns `session_grant_pending`, user can reply **`approve`** / **`ok`** / **`yes`** / **`i approve`**; bridge calls **`POST /obsidian/grant-session`** and re-sends the stored user request.
5. **Memory:** [`brain.py`](../../backend/brain.py) passes dual **full + Short (Discord)** text into `_safe_observe` for Discord-sourced requests only.
6. **Web UI:** [`useChat.ts`](../../frontend/src/hooks/useChat.ts) treats the same approve phrases like the **Allow Obsidian writes** button (no clearing `pendingObsidianResendRef` before grant).

**Out of scope for 11a:** STT, slash commands, threading polish, policy-driven summaries, merging sessions with the web UI.

---

## What you need to do (before / while 11a)

1. **Discord Developer Portal** ([Discord Applications](https://discord.com/developers/applications)):
   - Create an **Application** and a **Bot**.
   - Copy the **bot token** (keep secret). Reset it if it ever leaks.
   - Under **Bot** → enable **Message Content Intent** (required for reading normal message text in most libraries).
2. **Invite the bot** to your private server (or enable DM):
   - Generate an invite URL with scopes **`bot`** and permissions at least: **Read Messages / View Channels**, **Send Messages**, **Read Message History** (and **Attach Files** if you add voice later).
3. **Arnis Personal in AP:**
   - Ensure the project exists and note the **exact** `project` string the app uses (folder name).
   - If it differs from `Arnis Personal`, put that exact value in `AP_PROJECT` for the bot.
4. **Runtime:**
   - Start AP: `uvicorn` on port 8000 (or set `AP_BASE_URL` to match).
   - `cd discord-bridge`, `pip install -r requirements.txt`, copy `env.example` → `.env`, set `DISCORD_BOT_TOKEN`, run `python bot.py`.

---

## Later checklist (post–11a)

- [ ] Optional: `/process` + log trace on failure.
- [ ] Snippet quality: policy field or LLM summarization.
- [ ] Agent mode toggle (command or env).
- [ ] Voice message → STT → same pipeline.
- [ ] Optional mapping: multiple channels → multiple `session_id`s.
- [ ] Multi-worker uvicorn: persist Obsidian session grants outside process memory.

---

*Phase 11a = bridge in `discord-bridge/` + dual history line in backend + web/Discord Obsidian approve paths.*
