"""Heuristic Discord-friendly summary (Phase 11a)."""


def discord_snippet(full_text: str, max_chars: int = 350) -> str:
    """
    Short line for mobile: first paragraph or truncate with ellipsis.
    Strips common markdown noise lightly; does not parse full MD.
    """
    text = (full_text or "").strip()
    if not text:
        return "(no text)"

    # First "paragraph" = up to first double newline
    para = text.split("\n\n", 1)[0].strip()
    one_line = " ".join(para.split())
    if len(one_line) <= max_chars:
        return one_line

    cut = one_line[: max_chars - 1].rsplit(" ", 1)[0]
    if len(cut) < max_chars // 2:
        cut = one_line[: max_chars - 1]
    return cut.rstrip() + "…"
