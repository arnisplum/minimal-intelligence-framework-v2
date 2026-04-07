"""
Code Awareness & Navigation — intelligent codebase understanding.

Two responsibilities:

1. PATH RESOLUTION — smart lookup for fuzzy/bare file references.
   Accepts "executor.py", "brain", "retriever", "memory/router" etc.
   and resolves to the correct project-relative path.

2. NAVIGATION HELPERS — higher-level functions that compose stable
   tree-sitter capabilities into architecture-level answers.

Built on: code.analyze, code.read, code.metadata (stable v1 surface only).

Usage:
    from code_awareness import resolve_file_path, read_code_file

    path = resolve_file_path("executor")      # → "backend/executor.py"
    result = await read_code_file(path)
    summary = await summarize_subsystem("backend/memory")
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from tool_executor import execute_tool

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# File index — built once at startup, used for fuzzy path resolution
# ---------------------------------------------------------------------------

_FILE_INDEX: list[str] = []
_PROJECT_ROOT: str = ""

_EXCLUDED_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "dist", "build",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".cursor",
}

_SOURCE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".yaml", ".yml",
    ".md", ".toml", ".cfg", ".ini", ".sh", ".html", ".css",
}


def build_file_index(project_root: str) -> None:
    """Walk the project tree and cache all source file paths (relative)."""
    global _FILE_INDEX, _PROJECT_ROOT
    _PROJECT_ROOT = project_root
    files = []

    for dirpath, dirnames, filenames in os.walk(project_root):
        dirnames[:] = [d for d in dirnames if d not in _EXCLUDED_DIRS]
        for fname in filenames:
            if Path(fname).suffix in _SOURCE_EXTENSIONS:
                abs_path = os.path.join(dirpath, fname)
                rel_path = os.path.relpath(abs_path, project_root)
                files.append(rel_path)

    _FILE_INDEX = sorted(files)
    logger.info("Code file index built: %d files from %s", len(_FILE_INDEX), project_root)


def get_file_index() -> list[str]:
    """Return the current file index (for inspection/debugging)."""
    return list(_FILE_INDEX)


# ---------------------------------------------------------------------------
# Path resolution — fuzzy matching for bare filenames and partial paths
# ---------------------------------------------------------------------------

_COMMON_PREFIXES = [
    "",
    "backend/",
    "backend/memory/",
    "backend/memory/storage/",
    "backend/memory/engine/",
    "backend/memory/retrieval/",
    "backend/memory/routing/",
    "backend/memory/compression/",
    "backend/memory/promotion/",
    "backend/tools/",
    "backend/prompts/",
    "docs/",
    "docs/logic/",
]


def resolve_file_path(query: str) -> dict[str, Any]:
    """Resolve a fuzzy file reference to a project-relative path.

    Accepts:
        "executor.py"              → backend/executor.py
        "executor"                 → backend/executor.py
        "brain"                    → backend/brain.py
        "retriever.py"             → backend/memory/retrieval/retriever.py
        "memory/router"            → backend/memory/routing/router.py
        "backend/brain.py"         → backend/brain.py (direct match)
        "schemas"                  → backend/schemas.py

    Returns:
        {"resolved": "backend/executor.py", "exact": True}
        {"resolved": "backend/executor.py", "exact": False, "candidates": [...]}
        {"resolved": None, "candidates": [...]}   — ambiguous, multiple matches
        {"resolved": None, "candidates": []}      — nothing found
    """
    query = query.strip().strip("/")

    if not query:
        return {"resolved": None, "candidates": [], "reason": "empty query"}

    # 1. Exact match in index
    if query in _FILE_INDEX:
        return {"resolved": query, "exact": True}

    # 2. Try common prefixes with the query as-is
    for prefix in _COMMON_PREFIXES:
        candidate = prefix + query
        if candidate in _FILE_INDEX:
            return {"resolved": candidate, "exact": True}

    # 3. Try appending common extensions
    extensions_to_try = [".py", ".md", ".json", ".yaml"]
    for ext in extensions_to_try:
        if not query.endswith(ext):
            for prefix in _COMMON_PREFIXES:
                candidate = prefix + query + ext
                if candidate in _FILE_INDEX:
                    return {"resolved": candidate, "exact": True}

    # 4. Try partial directory matching: "memory/router" → find files whose
    #    path contains the query segments as a subsequence
    if "/" in query:
        parts = query.lower().split("/")
        segment_matches = []
        for f in _FILE_INDEX:
            f_lower = f.lower()
            if all(part in f_lower for part in parts):
                segment_matches.append(f)
        if len(segment_matches) == 1:
            return {"resolved": segment_matches[0], "exact": False, "candidates": segment_matches}
        if segment_matches:
            # Try to narrow by stem match on last segment
            last = parts[-1]
            stem_match = [m for m in segment_matches if Path(m).stem.lower() == last]
            if len(stem_match) == 1:
                return {"resolved": stem_match[0], "exact": False, "candidates": segment_matches}
            return {"resolved": None, "candidates": segment_matches, "reason": "multiple matches"}

    # 5. Fuzzy: find all files whose basename or path contains the query
    query_lower = query.lower().replace("\\", "/")
    matches = []

    for f in _FILE_INDEX:
        f_lower = f.lower()
        basename = os.path.basename(f_lower)
        stem = Path(basename).stem

        if query_lower == basename or query_lower == stem:
            matches.append(f)
        elif query_lower in f_lower:
            matches.append(f)

    # Filter out __init__.py unless explicitly requested
    if "__init__" not in query_lower:
        meaningful = [m for m in matches if "__init__.py" not in m]
        if meaningful:
            matches = meaningful

    if len(matches) == 1:
        return {"resolved": matches[0], "exact": False, "candidates": matches}

    if len(matches) > 1:
        exact_stems = [m for m in matches if Path(m).stem.lower() == query_lower]
        if len(exact_stems) == 1:
            return {"resolved": exact_stems[0], "exact": False, "candidates": matches}
        return {"resolved": None, "candidates": matches, "reason": "multiple matches"}

    return {"resolved": None, "candidates": [], "reason": "no match found"}


# ---------------------------------------------------------------------------
# Subsystem mapping — knows which directories are logical subsystems
# ---------------------------------------------------------------------------

_SUBSYSTEMS = {
    "memory": {
        "root": "backend/memory",
        "description": "Memory engine — observe, classify, route, compress, promote, retrieve",
        "key_files": [
            "backend/memory/__init__.py",
            "backend/memory/mem_config.py",
            "backend/memory/llm.py",
            "backend/memory/engine/pipeline.py",
            "backend/memory/engine/classifier.py",
            "backend/memory/engine/observer.py",
            "backend/memory/routing/router.py",
            "backend/memory/retrieval/retriever.py",
            "backend/memory/compression/compressor.py",
            "backend/memory/promotion/promoter.py",
            "backend/memory/storage/project.py",
            "backend/memory/storage/personal.py",
            "backend/memory/storage/system.py",
            "backend/memory/storage/base.py",
        ],
    },
    "decision": {
        "root": "backend",
        "description": "Decision layer — AI semantic evaluation of user intent",
        "key_files": [
            "backend/decision.py",
            "backend/prompts/decision_system.md",
        ],
    },
    "constraint": {
        "root": "backend",
        "description": "Constraint layer — system rules, permissions, feasibility checks",
        "key_files": [
            "backend/constraint.py",
            "backend/policy.json",
            "backend/policy_loader.py",
        ],
    },
    "executor": {
        "root": "backend",
        "description": "Execution layer — performs the final allowed action",
        "key_files": [
            "backend/executor.py",
            "backend/tool_executor.py",
            "backend/tool_router.py",
            "backend/prompts/executor_system.md",
        ],
    },
    "tools": {
        "root": "backend/tools",
        "description": "MCP tool bridges — map capabilities to MCP servers",
        "key_files": [
            "backend/tools/mcp_web_search.py",
            "backend/tools/mcp_filesystem.py",
            "backend/tools/mcp_treesitter.py",
            "backend/mcp_client.py",
        ],
    },
    "pipeline": {
        "root": "backend",
        "description": "Full orchestration pipeline — understand → decide → constrain → execute → remember",
        "key_files": [
            "backend/brain.py",
            "backend/main.py",
            "backend/schemas.py",
        ],
    },
}


def subsystem_index_definitions() -> dict[str, dict[str, Any]]:
    """Deep copy of subsystem roots, descriptions, and key_files for repo index JSON."""
    import copy

    return copy.deepcopy(_SUBSYSTEMS)


def _match_subsystem(query: str) -> str | None:
    """Match a query to a known subsystem name."""
    q = query.lower().strip()
    for name in _SUBSYSTEMS:
        if name in q:
            return name
    aliases = {
        "tools": ["mcp", "tool", "bridge", "capabilities"],
        "pipeline": ["brain", "orchestration", "flow", "pipeline"],
        "decision": ["decide", "intent", "semantic"],
        "constraint": ["rules", "policy", "permissions", "governance"],
        "executor": ["execute", "action", "run"],
        "memory": ["remember", "recall", "retrieval", "compression", "promotion"],
    }
    for name, words in aliases.items():
        if any(w in q for w in words):
            return name
    return None


# ---------------------------------------------------------------------------
# Navigation helpers — compose stable capabilities into higher-level answers
# ---------------------------------------------------------------------------

async def summarize_subsystem(query: str) -> dict[str, Any]:
    """Summarize a subsystem by reading its key files' metadata.

    Accepts subsystem names ("memory"), directory paths ("backend/memory"),
    or descriptive queries ("the memory module").
    """
    subsystem_name = _match_subsystem(query)
    if not subsystem_name:
        return {
            "success": False,
            "result": None,
            "error": f"Unknown subsystem: '{query}'. Known: {', '.join(_SUBSYSTEMS.keys())}",
        }

    info = _SUBSYSTEMS[subsystem_name]
    files_in_subsystem = [f for f in _FILE_INDEX if f.startswith(info["root"])]

    file_details = []
    for f in info["key_files"]:
        if f in _FILE_INDEX:
            meta_result = await execute_tool("code.metadata", {"path": f})
            raw = meta_result.get("result", {})
            if isinstance(raw, dict) and raw.get("success"):
                file_details.append(f"- {f} ({raw.get('result', {}).get('lines', '?')} lines)")
            else:
                file_details.append(f"- {f}")
        else:
            file_details.append(f"- {f} (not found)")

    summary = (
        f"## Subsystem: {subsystem_name}\n\n"
        f"{info['description']}\n\n"
        f"**Root:** {info['root']}\n"
        f"**Total files:** {len(files_in_subsystem)}\n\n"
        f"### Key files:\n" + "\n".join(file_details)
    )

    return {"success": True, "result": summary, "error": None}


async def map_backend_architecture() -> dict[str, Any]:
    """High-level map of the entire backend architecture."""
    lines = [
        "## Backend Architecture\n",
        "**Core formula:** Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )\n",
        "### Subsystems:\n",
    ]
    for name, info in _SUBSYSTEMS.items():
        file_count = len([f for f in _FILE_INDEX if f.startswith(info["root"])])
        lines.append(f"- **{name}** — {info['description']} ({file_count} files)")

    lines.append(f"\n### Total project files: {len(_FILE_INDEX)}")

    py_count = len([f for f in _FILE_INDEX if f.endswith(".py")])
    md_count = len([f for f in _FILE_INDEX if f.endswith(".md")])
    json_count = len([f for f in _FILE_INDEX if f.endswith(".json")])
    lines.append(f"- Python: {py_count}")
    lines.append(f"- Markdown: {md_count}")
    lines.append(f"- JSON: {json_count}")

    return {"success": True, "result": "\n".join(lines), "error": None}


async def map_memory_architecture() -> dict[str, Any]:
    """Detailed map of the memory subsystem specifically."""
    mem_files = [f for f in _FILE_INDEX if f.startswith("backend/memory")]

    by_dir: dict[str, list[str]] = {}
    for f in mem_files:
        parent = str(Path(f).parent)
        by_dir.setdefault(parent, []).append(os.path.basename(f))

    lines = [
        "## Memory Architecture\n",
        "**Pipeline:** observe → classify → route → write → compress → promote → retrieve\n",
        "**Data location:** ~/.ap/memory/\n",
        "### Module structure:\n",
    ]
    for directory in sorted(by_dir.keys()):
        lines.append(f"\n**{directory}/**")
        for fname in sorted(by_dir[directory]):
            lines.append(f"  - {fname}")

    lines.append(f"\n**Total memory module files:** {len(mem_files)}")
    return {"success": True, "result": "\n".join(lines), "error": None}


async def find_integration_points(feature: str) -> dict[str, Any]:
    """Find where a feature/module connects to the rest of the system.

    Searches the file index for files likely related to the feature,
    then reads them to identify imports and cross-references.
    """
    resolution = resolve_file_path(feature)
    subsystem = _match_subsystem(feature)

    integration_files = []

    if subsystem:
        info = _SUBSYSTEMS[subsystem]
        integration_files = list(info["key_files"])
    elif resolution["resolved"]:
        integration_files = [resolution["resolved"]]
    elif resolution["candidates"]:
        integration_files = resolution["candidates"][:5]

    if not integration_files:
        return {
            "success": False,
            "result": None,
            "error": f"Could not find files related to '{feature}'",
        }

    results = []
    for f in integration_files:
        if not f.endswith(".py"):
            continue
        read_result = await execute_tool("code.read", {"path": f})
        raw = read_result.get("result", {})
        content = ""
        if isinstance(raw, dict):
            content = raw.get("result", "") or ""
        elif isinstance(raw, str):
            content = raw

        imports = [
            line.strip() for line in content.split("\n")
            if line.strip().startswith(("import ", "from "))
        ]
        if imports:
            results.append(f"**{f}** imports:\n" + "\n".join(f"  - {imp}" for imp in imports[:15]))

    if not results:
        return {
            "success": True,
            "result": f"No Python import relationships found for '{feature}'.",
            "error": None,
        }

    return {
        "success": True,
        "result": "## Integration Points\n\n" + "\n\n".join(results),
        "error": None,
    }


# ---------------------------------------------------------------------------
# Original stable wrappers (unchanged API)
# ---------------------------------------------------------------------------

async def analyze_project_structure() -> dict[str, Any]:
    """High-level project overview: languages, file counts, structure."""
    return await execute_tool("code.analyze", {"path": ""})


async def analyze_file_structure(path: str) -> dict[str, Any]:
    """AST / structural overview of a single source file."""
    if not path:
        return {"success": False, "result": None, "error": "path is required", "attempts": 0, "elapsed": 0}
    return await execute_tool("code.analyze", {"path": path})


async def read_code_file(
    path: str,
    start_line: int | None = None,
    max_lines: int | None = None,
) -> dict[str, Any]:
    """Read a source file, optionally scoped to a line range."""
    if not path:
        return {"success": False, "result": None, "error": "path is required", "attempts": 0, "elapsed": 0}
    args: dict[str, Any] = {"path": path}
    if start_line is not None:
        args["start_line"] = start_line
    if max_lines is not None:
        args["max_lines"] = max_lines
    return await execute_tool("code.read", args)


async def get_code_file_metadata(path: str) -> dict[str, Any]:
    """File metadata: language, size in bytes, line count, timestamps."""
    if not path:
        return {"success": False, "result": None, "error": "path is required", "attempts": 0, "elapsed": 0}
    return await execute_tool("code.metadata", {"path": path})
