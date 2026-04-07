"""filesystem.read bridge: files use read_text_file; directories use list_directory."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))


@pytest.mark.asyncio
async def test_read_file_uses_list_directory_for_dir(tmp_path: Path) -> None:
    from tools import mcp_filesystem

    d = tmp_path / "folder"
    d.mkdir()

    calls: list[tuple[str, str, dict]] = []

    async def fake_call(server: str, tool: str, args: dict) -> dict:
        calls.append((server, tool, args))
        if tool == "list_directory":
            return {"success": True, "result": "a.txt\nb/", "error": None}
        return {"success": False, "result": None, "error": "unexpected"}

    with patch.object(mcp_filesystem.mcp, "is_connected", return_value=True):
        with patch.object(mcp_filesystem.mcp, "call_tool", new=AsyncMock(side_effect=fake_call)):
            out = await mcp_filesystem.read_file(path=str(d))

    assert out["success"] is True
    assert "(directory:" in (out["result"] or "")
    assert "a.txt" in (out["result"] or "")
    assert calls == [("filesystem", "list_directory", {"path": str(d)})]


@pytest.mark.asyncio
async def test_read_file_uses_read_text_for_file(tmp_path: Path) -> None:
    from tools import mcp_filesystem

    f = tmp_path / "x.txt"
    f.write_text("hello", encoding="utf-8")

    calls: list[tuple[str, str, dict]] = []

    async def fake_call(server: str, tool: str, args: dict) -> dict:
        calls.append((server, tool, args))
        if tool == "read_text_file":
            return {"success": True, "result": "hello", "error": None}
        return {"success": False, "result": None, "error": "unexpected"}

    with patch.object(mcp_filesystem.mcp, "is_connected", return_value=True):
        with patch.object(mcp_filesystem.mcp, "call_tool", new=AsyncMock(side_effect=fake_call)):
            out = await mcp_filesystem.read_file(path=str(f))

    assert out["success"] is True
    assert out["result"] == "hello"
    expected_path = str(f.resolve())
    assert calls == [("filesystem", "read_text_file", {"path": expected_path})]


@pytest.mark.asyncio
async def test_read_file_eisdir_fallback_when_isdir_missed(tmp_path: Path) -> None:
    """If local isdir disagrees with MCP, read_text_file EISDIR → list_directory."""
    from tools import mcp_filesystem

    d = tmp_path / "only_mcp_knows"
    d.mkdir()

    calls: list[tuple[str, str, dict]] = []

    async def fake_call(server: str, tool: str, args: dict) -> dict:
        calls.append((server, tool, args))
        if tool == "read_text_file":
            return {
                "success": False,
                "result": None,
                "error": "EISDIR: illegal operation on a directory, read",
            }
        if tool == "list_directory":
            return {"success": True, "result": "ok.txt", "error": None}
        return {"success": False, "result": None, "error": "unexpected"}

    with patch.object(mcp_filesystem.mcp, "is_connected", return_value=True):
        with patch.object(mcp_filesystem.mcp, "call_tool", new=AsyncMock(side_effect=fake_call)):
            with patch.object(mcp_filesystem.os.path, "isdir", return_value=False):
                out = await mcp_filesystem.read_file(path=str(d))

    assert out["success"] is True
    assert "ok.txt" in (out["result"] or "")
    assert [c[1] for c in calls] == ["read_text_file", "list_directory"]
