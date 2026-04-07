"""
AP Discord bridge — Phase 11a.

Run from repo root or this folder:
  cd discord-bridge && pip install -r requirements.txt
  export DISCORD_BOT_TOKEN=...   # or use .env (see README)
  python bot.py

Requires AP backend: uvicorn main:app (e.g. port 8000).
"""

from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path

import discord
import httpx
from dotenv import load_dotenv

from snippet import discord_snippet

# Prefer discord-bridge/.env; if DISCORD_BOT_TOKEN is missing, fall back to backend/.env
_bridge_dir = Path(__file__).resolve().parent
_env_bridge = _bridge_dir / ".env"
_env_backend = _bridge_dir.parent / "backend" / ".env"
load_dotenv(_env_bridge)
if not os.environ.get("DISCORD_BOT_TOKEN", "").strip() and _env_backend.is_file():
    load_dotenv(_env_backend)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger("ap-discord-bridge")

DISCORD_LIMIT = 1900  # stay under 2000; leave room for prefix

_APPROVE_RE = re.compile(
    r"^(yes|yep|approve|approved|ok|okay|i approve|confirm)\.?$",
    re.IGNORECASE,
)


def _env_bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name, "").strip().lower()
    if not v:
        return default
    return v in ("1", "true", "yes", "on")


def _split_discord_chunks(text: str, limit: int = DISCORD_LIMIT) -> list[str]:
    text = text or ""
    if len(text) <= limit:
        return [text] if text else ["(empty response)"]
    chunks: list[str] = []
    rest = text
    while rest:
        if len(rest) <= limit:
            chunks.append(rest)
            break
        split_at = rest.rfind("\n", 0, limit)
        if split_at < limit // 2:
            split_at = limit
        chunks.append(rest[:split_at])
        rest = rest[split_at:].lstrip("\n")
    return chunks


def _parse_channel_id(raw: str | None) -> int | None:
    if not raw or not str(raw).strip():
        return None
    try:
        return int(str(raw).strip())
    except ValueError:
        log.warning("DISCORD_CHANNEL_ID invalid, ignoring: %r", raw)
        return None


class APDiscordBot(discord.Client):
    def __init__(self, *, intents: discord.Intents) -> None:
        super().__init__(intents=intents)
        self.ap_base = os.environ.get("AP_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
        self.ap_project = os.environ.get("AP_PROJECT", "Arnis Personal")
        self.ap_session = os.environ.get("AP_SESSION_ID", "arnis-personal-discord")
        self.ap_agent = _env_bool("AP_AGENT_MODE", False)
        self.ap_timeout = float(os.environ.get("AP_TIMEOUT_SECONDS", "600"))
        self.snippet_max = int(os.environ.get("SNIPPET_MAX_CHARS", "350"))
        # Send full text (chunked at DISCORD_LIMIT) until output exceeds this; then **Short:** only.
        self.full_threshold = int(os.environ.get("DISCORD_FULL_THRESHOLD", "1900"))
        self.allowed_channel_id = _parse_channel_id(os.environ.get("DISCORD_CHANNEL_ID"))
        self.allow_dms = _env_bool("DISCORD_ALLOW_DMS", True)
        self._http: httpx.AsyncClient | None = None
        # channel_id -> user_input to replay after Obsidian session grant
        self._pending_obsidian_replay: dict[int, str] = {}

    async def setup_hook(self) -> None:
        self._http = httpx.AsyncClient(timeout=self.ap_timeout)

    async def close(self) -> None:
        if self._http:
            await self._http.aclose()
            self._http = None
        await super().close()

    def _location_allowed(self, message: discord.Message) -> bool:
        if self.allowed_channel_id is not None:
            if message.guild is None:
                return self.allow_dms
            if message.channel.id == self.allowed_channel_id:
                return True
            return False
        if message.guild is None:
            return self.allow_dms
        return False

    async def _post_obsidian_grant(self) -> bool:
        if self._http is None:
            return False
        url = f"{self.ap_base}/obsidian/grant-session"
        try:
            resp = await self._http.post(
                url, json={"session_id": self.ap_session}
            )
            resp.raise_for_status()
            log.info("Obsidian session grant posted for %s", self.ap_session)
            return True
        except Exception:
            log.exception("Obsidian grant-session failed")
            return False

    async def _ask_ap(self, user_input: str, discord_message_id: str) -> dict | None:
        if self._http is None:
            return None
        ask_url = f"{self.ap_base}/ask"
        payload = {
            "user_input": user_input,
            "session_id": self.ap_session,
            "project": self.ap_project,
            "agent_mode": self.ap_agent,
            "metadata": {
                "source": "discord",
                "discord_message_id": discord_message_id,
            },
        }
        resp = await self._http.post(ask_url, json=payload)
        resp.raise_for_status()
        return resp.json()

    def _track_grant_pending(self, channel_id: int, user_text: str, data: dict) -> None:
        meta = data.get("metadata") or {}
        if meta.get("session_grant_pending") is True:
            self._pending_obsidian_replay[channel_id] = user_text
            log.debug("Stored Obsidian pending replay for channel %s", channel_id)
        else:
            self._pending_obsidian_replay.pop(channel_id, None)

    async def _send_discord_reply(self, message: discord.Message, output: str) -> None:
        """Single outbound message: full text if short enough, else Short: snippet only."""
        out = (output or "").strip()
        if not out:
            out = "(empty response)"
        if len(out) <= self.full_threshold:
            to_send = out
        else:
            snip = discord_snippet(out, max_chars=self.snippet_max)
            to_send = f"**Short:** {snip}"
        for chunk in _split_discord_chunks(to_send):
            try:
                await message.channel.send(chunk)
            except discord.HTTPException as e:
                log.warning("Discord send failed: %s", e)
                await message.channel.send("(Message too long or Discord error — see logs.)")
                break

    async def _run_pipeline_and_reply(self, message: discord.Message, user_text: str) -> None:
        if self._http is None:
            await message.channel.send("Bridge error: HTTP client not ready.")
            return

        ask_url = f"{self.ap_base}/ask"
        async with message.channel.typing():
            try:
                data = await self._ask_ap(user_text, str(message.id))
            except httpx.ConnectError:
                log.exception("Cannot reach AP at %s", ask_url)
                await message.channel.send(
                    f"Could not reach AP at `{self.ap_base}`. Is uvicorn running?"
                )
                return
            except httpx.HTTPStatusError as e:
                log.exception("AP returned error status: %s", e.response.status_code)
                await message.channel.send(
                    f"AP returned HTTP {e.response.status_code}. Check backend logs."
                )
                return
            except Exception:
                log.exception("Request to AP failed")
                await message.channel.send("Request to AP failed. Check bridge logs.")
                return

        if data is None:
            return

        output = (data.get("output") or "").strip()
        success = data.get("success", True)
        if not success and not output:
            output = "AP reported failure with no output message."

        self._track_grant_pending(message.channel.id, user_text, data)
        await self._send_discord_reply(message, output)

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return
        if not self._location_allowed(message):
            return

        user_text = (message.content or "").strip()
        if not user_text:
            return

        ch_id = message.channel.id

        # Typed approval: grant Obsidian and replay the stored request (same as web button)
        if _APPROVE_RE.match(user_text) and ch_id in self._pending_obsidian_replay:
            replay = self._pending_obsidian_replay.pop(ch_id)
            if not await self._post_obsidian_grant():
                await message.channel.send(
                    "Could not enable Obsidian for this session. Check bridge logs / AP."
                )
                self._pending_obsidian_replay[ch_id] = replay
                return
            await self._run_pipeline_and_reply(message, replay)
            return

        await self._run_pipeline_and_reply(message, user_text)


def main() -> None:
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if not token:
        log.error("Set DISCORD_BOT_TOKEN (see env.example)")
        sys.exit(1)

    allowed_ch = _parse_channel_id(os.environ.get("DISCORD_CHANNEL_ID"))
    allow_dms = _env_bool("DISCORD_ALLOW_DMS", True)
    if allowed_ch is None and not allow_dms:
        log.error("Set DISCORD_CHANNEL_ID or enable DISCORD_ALLOW_DMS=true")
        sys.exit(1)

    intents = discord.Intents.default()
    intents.message_content = True
    intents.dm_messages = True
    if allowed_ch is not None:
        intents.guilds = True
        intents.guild_messages = True

    client = APDiscordBot(intents=intents)
    client.run(token)


if __name__ == "__main__":
    main()
