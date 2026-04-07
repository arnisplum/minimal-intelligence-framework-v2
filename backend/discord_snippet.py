"""Heuristic Discord short line — keep in sync with discord-bridge/snippet.py."""


def discord_snippet(full_text: str, max_chars: int = 350) -> str:
    text = (full_text or "").strip()
    if not text:
        return "(no text)"
    para = text.split("\n\n", 1)[0].strip()
    one_line = " ".join(para.split())
    if len(one_line) <= max_chars:
        return one_line
    cut = one_line[: max_chars - 1].rsplit(" ", 1)[0]
    if len(cut) < max_chars // 2:
        cut = one_line[: max_chars - 1]
    return cut.rstrip() + "…"


def ai_output_with_discord_short(full_output: str, max_chars: int = 350) -> str:
    """Append labeled short line for chat_history when request came from Discord bridge."""
    short = discord_snippet(full_output, max_chars=max_chars)
    return f"{full_output}\n\n---\n**Short (Discord):** {short}\n"
