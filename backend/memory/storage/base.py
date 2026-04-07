"""
Base file I/O for memory storage.

All operations resolve paths relative to the memory base directory.
Supports the four write modes from the spec:
    rewrite   — overwrite file with new content
    append    — add to end of file
    edit      — add/modify/remove JSONL entries by id
    regenerate — same as rewrite, used semantically for derived outputs
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def read_md(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def write_md(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content + "\n", encoding="utf-8")
    logger.debug("Wrote %s (%d chars)", path.name, len(content))


def append_md(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(content + "\n")
    logger.debug("Appended to %s (%d chars)", path.name, len(content))


def read_json(path: Path) -> dict[str, Any] | list[Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def write_json(path: Path, data: dict[str, Any] | list[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logger.debug("Wrote JSON %s", path.name)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                logger.warning("Skipping malformed JSONL line in %s", path.name)
    return records


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def edit_jsonl(path: Path, record_id: str, new_record: dict[str, Any] | None) -> None:
    """Replace or remove a JSONL record by 'id' field.
    If new_record is None, the record is removed."""
    records = read_jsonl(path)
    updated = []
    for r in records:
        if r.get("id") == record_id:
            if new_record is not None:
                updated.append(new_record)
        else:
            updated.append(r)
    if new_record and not any(r.get("id") == record_id for r in records):
        updated.append(new_record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in updated) + ("\n" if updated else ""),
        encoding="utf-8",
    )
