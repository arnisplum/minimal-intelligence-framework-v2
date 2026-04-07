# Discord bridge (Phase 11a)

All **Discord ↔ AP** code for this feature lives in **`discord-bridge/`** so you can open one folder for debugging, logs, env, and dependencies without touching the main backend package layout.

## Layout

| File | Role |
|------|------|
| `bot.py` | Discord client, `POST /ask`, one outbound message (full if short, else **Short:** only); optional grant+replay if AP uses `session_grant` |
| `snippet.py` | Heuristic short line (same idea as `backend/discord_snippet.py` for history) |
| `requirements.txt` | Isolated deps (`discord.py`, `httpx`, `python-dotenv`) |
| `env.example` | Copy to `.env` — variable reference |
| `README.md` | This file |

Root `.gitignore` already ignores `.env`.

**Token location:** Set `DISCORD_BOT_TOKEN` in `discord-bridge/.env`, **or** in `backend/.env` — if the bridge file is missing or has no token, the bot loads `backend/.env` as a fallback (handy when you keep one env file for AP + Discord).

## Quick start

1. Create **Arnis Personal** (or matching `AP_PROJECT`) in AP; start backend:

   ```bash
   cd backend && uvicorn main:app --reload
   ```

2. Discord: application + bot, **Message Content Intent** on, invite bot with Read/Send/History.

3. Bridge:

   ```bash
   cd discord-bridge
   python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   cp env.example .env   # optional; token can live in ../backend/.env instead
   # Set DISCORD_BOT_TOKEN in .env here or in backend/.env
   python bot.py
   ```

### Start from AP web UI (optional)

1. In **`backend/.env`** set `AP_ALLOW_PROCESS_CONTROL=1` and restart **uvicorn**.
2. Open the AP app → right panel **Tools** → **Dependencies** → **Start** next to Discord bridge.

The backend spawns `discord-bridge/.venv/bin/python bot.py` (or the active `python` if there is no venv). Logs append to `discord-bridge/bridge_ui_launch.log`.

## Outbound messages (Discord)

- **One** bot message per turn (chunked only if the sent text exceeds Discord limits).
- If AP’s reply is **≤ `DISCORD_FULL_THRESHOLD`** characters (default **1900**): send the **full** text (chunked per message under Discord’s 2000 limit).
- If longer: send **`**Short:** {snippet}`** only (`SNIPPET_MAX_CHARS`).

## Obsidian writes from Discord

Vault writes (**obsidian.add_task**, lists, etc.) run **without** a prior approve step (policy: **inform_after**). You should not see a session-grant prompt for normal Obsidian tools.

If AP ever returns **`session_grant_pending`** (future caps added to `session_grant` in `policy.json`), the bridge still stores your last request: reply **`approve`** / **`ok`** / **`yes`** / **`i approve`** and it will call **`POST /obsidian/grant-session`** and re-run that stored message.

## Modes

- **DM only:** leave `DISCORD_CHANNEL_ID` empty, keep `DISCORD_ALLOW_DMS=true`. Message the bot in DM.
- **Guild channel:** set `DISCORD_CHANNEL_ID` to the numeric channel ID. Optionally set `DISCORD_ALLOW_DMS=true` to also allow DMs.

## Laptop chat history

For `metadata.source: discord`, AP appends a **`Short (Discord):`** line in stored `chat_history` (full answer + separator + short) so the web UI shows both while Discord may show only the short form for long replies.

## Debugging

- Bridge logs go to **stderr** (search `[ERROR]` / tracebacks).
- AP logs: terminal running `uvicorn`.
- Session history: AP project **Arnis Personal**, session **`arnis-personal-discord`** (or your `AP_SESSION_ID`).

**Note:** `grant_obsidian_session` is **in-memory** — only matters if you use non-empty `session_grant` in policy; then prefer a **single** uvicorn worker.

See `docs/AP update/phase-11-discord-bridge.md` for full design.
