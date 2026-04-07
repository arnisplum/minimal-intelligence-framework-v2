"""Tests for local_agent_tools repo index (snapshot + cache paths)."""

import json
import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(_BACKEND))


@pytest.fixture
def code_index_tmp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    d = tmp_path / "code_index"
    d.mkdir(parents=True)
    monkeypatch.setenv("AP_CODE_INDEX_ROOT", str(d))
    # policy_loader may already be imported in other tests; reload mem_config paths
    import importlib

    import memory.mem_config as mc

    importlib.reload(mc)
    return d


def test_read_snapshot_missing(code_index_tmp: Path) -> None:
    from local_agent_tools.repo_index import read_snapshot_text

    snap = read_snapshot_text("summary")
    assert snap["ok"] is False
    assert "refresh_index" in snap["text"]


def test_read_snapshot_present(code_index_tmp: Path) -> None:
    from local_agent_tools.repo_index import read_snapshot_text

    (code_index_tmp / "repo_overview.md").write_text("# Hello\n", encoding="utf-8")
    (code_index_tmp / "module_map.json").write_text(
        json.dumps({"generated_at": "t", "subsystems": {"a": {}}, "total_indexed_files": 1}),
        encoding="utf-8",
    )
    snap = read_snapshot_text("summary")
    assert snap["ok"] is True
    assert "Hello" in snap["text"]
    assert "module_map" in snap["text"].lower() or "Subsystems" in snap["text"]


def test_tools_register_after_import() -> None:
    import importlib

    import tool_router

    importlib.import_module("local_agent_tools")
    from tool_router import resolve

    assert resolve("code.repo_snapshot") is not None
    assert resolve("code.refresh_index") is not None
    assert resolve("code.subsystem_overview") is not None


@pytest.mark.asyncio
async def test_refresh_repo_index_writes_artifacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Full refresh with mocked code.metadata — no Tree-sitter MCP required."""
    import importlib

    monkeypatch.setenv("AP_CODE_INDEX_ROOT", str(tmp_path))
    import memory.mem_config as mc

    importlib.reload(mc)

    repo_root = Path(__file__).resolve().parent.parent

    async def fake_execute_tool(
        capability: str,
        args: dict | None = None,
        **kwargs: object,
    ) -> dict:
        if capability != "code.metadata":
            raise AssertionError(f"unexpected capability: {capability}")
        return {
            "success": True,
            "result": {
                "success": True,
                "result": {"lines": 10, "language": "python"},
                "error": None,
            },
            "error": None,
            "attempts": 1,
            "elapsed": 0.0,
        }

    monkeypatch.setattr("tool_executor.execute_tool", fake_execute_tool)
    monkeypatch.setattr(
        "local_agent_tools.repo_index.resolve_index_root",
        lambda: repo_root,
    )

    from local_agent_tools.repo_index import refresh_repo_index

    info = await refresh_repo_index(max_metadata_files=2)
    assert info.get("success") is True
    assert (tmp_path / "repo_overview.md").is_file()
    assert (tmp_path / "module_map.json").is_file()
    assert info["metadata_samples"] == 2
