"""Per-project tool scope: denylist of capabilities stored in project_dir."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from memory.mem_config import project_dir

logger = logging.getLogger(__name__)

TOOL_SCOPE_FILENAME = "tool_scope.json"


def tool_scope_path(project: str) -> Path:
    return project_dir(project) / TOOL_SCOPE_FILENAME


def load_disabled_capabilities(project: str | None) -> frozenset[str]:
    """Return capability names disabled for this project (denylist)."""
    if not project or not str(project).strip():
        return frozenset()
    path = tool_scope_path(project)
    if not path.is_file():
        return frozenset()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("Invalid tool_scope.json for project %r: %s", project, e)
        return frozenset()
    raw = data.get("disabled_capabilities")
    if not isinstance(raw, list):
        return frozenset()
    out: set[str] = set()
    for x in raw:
        if isinstance(x, str) and x.strip():
            out.add(x.strip())
    return frozenset(out)


def save_tool_scope(project: str, disabled: list[str]) -> None:
    """Write denylist. Caller must validate capability names."""
    path = tool_scope_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "disabled_capabilities": sorted(set(disabled)),
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
