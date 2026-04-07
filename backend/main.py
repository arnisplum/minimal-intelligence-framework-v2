"""
FastAPI entry point for the AP Personal AI Backend.

Routes:
    POST /process       — run a request through the full pipeline
    GET  /health        — liveness check
    GET  /capabilities  — list available capability families

Core formula visible at every layer:
    Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )
"""

from __future__ import annotations

import asyncio
import importlib
import logging
import os
import pkgutil
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware

import tools as tools_package
from brain import process, process_stream
from config import settings
from mcp_client import mcp
from schemas import ExecutionResult, PipelineTrace, TaskRequest
from tool_router import available_capabilities

_logger = logging.getLogger(__name__)


def _safe_upload_basename(name: str) -> str:
    base = Path(name).name
    base = re.sub(r"[^a-zA-Z0-9._-]+", "_", base).strip("._") or "file"
    return base[:180]


def _validate_llm_provider_request(request: TaskRequest) -> None:
    """Reject unknown llm_provider ids and missing API keys before the pipeline runs."""
    from policy_loader import get_llm_provider_spec, list_llm_provider_ids

    pid = (request.llm_provider or "").strip() or None
    if not pid:
        return
    spec = get_llm_provider_spec(pid)
    if spec is None:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "Unknown llm_provider",
                "llm_provider": pid,
                "valid_ids": list_llm_provider_ids(),
            },
        )
    if spec.api_key_env == "dashscope" and not settings.dashscope_api_key.strip():
        raise HTTPException(
            status_code=400,
            detail="DASHSCOPE_API_KEY is not set (required for this llm_provider)",
        )
    if spec.api_key_env == "openai" and not settings.openai_api_key.strip():
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY is not set (required for this llm_provider)",
        )


def _register_tools() -> None:
    """Auto-import every module in the tools/ package so their
    @register_tool decorators fire at startup."""
    for module_info in pkgutil.iter_modules(tools_package.__path__):
        importlib.import_module(f"tools.{module_info.name}")
    importlib.import_module("local_agent_tools")  # Tier-1 repo index tools (@register_tool)


async def _connect_mcp_servers() -> None:
    """Connect to configured MCP servers at startup.

    Independent servers connect in parallel via asyncio.gather() for
    faster startup.  Tree-sitter has post-connect configuration steps
    that run after its own connection completes.
    """

    async def _connect_exa() -> None:
        if not settings.exa_api_key:
            _logger.warning("EXA_API_KEY not set — Exa MCP server will not be available")
            return
        exa_args = [a.strip() for a in settings.exa_mcp_args.split(",")]
        env = {**os.environ, "EXA_API_KEY": settings.exa_api_key}
        try:
            await mcp.connect_stdio(
                "exa", command=settings.exa_mcp_command, args=exa_args, env=env,
            )
        except Exception:
            _logger.exception("Failed to connect Exa MCP server")

    async def _connect_treesitter() -> None:
        if not settings.treesitter_mcp_project_dir:
            _logger.warning(
                "TREESITTER_MCP_PROJECT_DIR not set — Tree-sitter MCP server will not be available"
            )
            return
        ts_args = []
        if settings.treesitter_mcp_args:
            ts_args = [a.strip() for a in settings.treesitter_mcp_args.split(",")]
        try:
            await mcp.connect_stdio(
                "treesitter",
                command=settings.treesitter_mcp_command,
                args=ts_args,
            )
            from tools.mcp_treesitter import configure, register_project
            from code_awareness import build_file_index

            config_path = Path(__file__).parent / "treesitter_config.yaml"
            if config_path.exists():
                await configure(str(config_path))

            await register_project(settings.treesitter_mcp_project_dir)
            build_file_index(settings.treesitter_mcp_project_dir)
        except Exception:
            _logger.exception("Failed to connect Tree-sitter MCP server")

    async def _connect_git() -> None:
        if not settings.git_mcp_repo_dir:
            _logger.warning(
                "GIT_MCP_REPO_DIR not set — Git MCP server will not be available"
            )
            return
        git_args = [a.strip() for a in settings.git_mcp_args.split(",")]
        try:
            await mcp.connect_stdio(
                "git", command=settings.git_mcp_command, args=git_args,
            )
        except Exception:
            _logger.exception("Failed to connect Git MCP server")

    async def _connect_filesystem() -> None:
        allowed_dirs = settings.filesystem_mcp_allowed_dirs
        if not allowed_dirs:
            _logger.warning(
                "FILESYSTEM_MCP_ALLOWED_DIRS not set — Filesystem MCP server will not be available"
            )
            return
        fs_args = [a.strip() for a in settings.filesystem_mcp_args.split(",")]
        fs_args.extend(d.strip() for d in allowed_dirs.split(",") if d.strip())
        try:
            await mcp.connect_stdio(
                "filesystem", command=settings.filesystem_mcp_command, args=fs_args,
            )
        except Exception:
            _logger.exception("Failed to connect Filesystem MCP server")

    async def _connect_google_workspace() -> None:
        """Google Workspace (Gmail, Drive, …) via PyPI package workspace-mcp (stdio).

        OAuth may require a browser on first run; if redirect port clashes with AP (e.g. :8000),
        set GOOGLE_OAUTH_REDIRECT_URI and/or complete OAuth once with `workspace-mcp` interactively
        so tokens exist under GOOGLE_MCP_CREDENTIALS_DIR before starting AP.
        """
        if not settings.google_workspace_mcp_enabled:
            return
        cid = settings.google_oauth_client_id.strip()
        csec = settings.google_oauth_client_secret.strip()
        if not cid or not csec:
            _logger.warning(
                "Google Workspace MCP enabled but GOOGLE_OAUTH_CLIENT_ID / "
                "GOOGLE_OAUTH_CLIENT_SECRET missing — skipping connection"
            )
            return
        gw_args = [a.strip() for a in settings.google_workspace_mcp_args.split(",") if a.strip()]
        if not gw_args:
            gw_args = ["workspace-mcp", "--tool-tier", "core"]
        env = {**os.environ}
        env["GOOGLE_OAUTH_CLIENT_ID"] = cid
        env["GOOGLE_OAUTH_CLIENT_SECRET"] = csec
        if settings.google_oauth_redirect_uri.strip():
            env["GOOGLE_OAUTH_REDIRECT_URI"] = settings.google_oauth_redirect_uri.strip()
        if settings.google_mcp_credentials_dir.strip():
            env["GOOGLE_MCP_CREDENTIALS_DIR"] = settings.google_mcp_credentials_dir.strip()
        if settings.oauthlib_insecure_transport:
            env["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
        try:
            await mcp.connect_stdio(
                "google_workspace",
                command=settings.google_workspace_mcp_command,
                args=gw_args,
                env=env,
            )
        except Exception:
            _logger.exception("Failed to connect Google Workspace MCP server")

    async def _connect_runway() -> None:
        """Runway ML API (video/image) via npm package runway-api-mcp-server (stdio)."""
        if not settings.runway_mcp_enabled:
            return
        secret = (settings.runwayml_api_secret or "").strip()
        if not secret:
            _logger.warning(
                "RUNWAY_MCP_ENABLED but RUNWAYML_API_SECRET (or RUNWAY_API_KEY) missing "
                "— Runway MCP server will not be available"
            )
            return
        rw_args = [a.strip() for a in settings.runway_mcp_args.split(",") if a.strip()]
        if not rw_args:
            rw_args = ["-y", "runway-api-mcp-server"]
        env = {**os.environ, "RUNWAYML_API_SECRET": secret}
        timeout = (settings.runway_mcp_tool_timeout or "").strip()
        if timeout:
            env["MCP_TOOL_TIMEOUT"] = timeout
        try:
            await mcp.connect_stdio(
                "runway",
                command=settings.runway_mcp_command,
                args=rw_args,
                env=env,
            )
        except Exception:
            _logger.exception("Failed to connect Runway MCP server")

    await asyncio.gather(
        _connect_exa(),
        _connect_treesitter(),
        _connect_git(),
        _connect_filesystem(),
        _connect_google_workspace(),
        _connect_runway(),
    )


async def _check_computer_use() -> None:
    """Verify host prerequisites for real desktop computer use."""
    if not settings.computer_use_enabled:
        _logger.info("Computer use disabled")
        return
    import shutil
    missing = [t for t in ("xdotool",) if not shutil.which(t)]
    if missing:
        _logger.warning("Computer use: missing host tools: %s", missing)
    else:
        _logger.info("Computer use ready (xdotool + PIL on host X11 display)")


async def _check_local_llm() -> None:
    """Check if local Ollama is reachable when config points to it."""
    from policy_loader import PolicyLLM
    import os

    urls_to_check: set[str] = set()
    for url in (PolicyLLM.classifier_base_url, PolicyLLM.memory_base_url, PolicyLLM.llm_base_url):
        if url and "localhost" in url:
            urls_to_check.add(url.rstrip("/v1").rstrip("/"))

    profile = os.environ.get("AP_POLICY_PROFILE", "default")

    if not urls_to_check:
        _logger.info("Local LLM: no local endpoints configured (profile=%s)", profile)
        return

    import httpx
    for base in urls_to_check:
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(f"{base}/api/tags", timeout=5)
                if r.status_code == 200:
                    models = [m["name"] for m in r.json().get("models", [])]
                    _logger.info("Local LLM ready: %s — models: %s (profile=%s)", base, models, profile)
                else:
                    _logger.warning("Local LLM at %s returned status %d (profile=%s)", base, r.status_code, profile)
        except Exception:
            _logger.warning(
                "Local LLM at %s is not reachable (profile=%s). "
                "Classification will fail if it depends on this endpoint. "
                "Start Ollama with: systemctl start ollama",
                base, profile,
            )


def _init_memory_system() -> None:
    """Ensure memory directory structure and run initial system scan if needed."""
    from memory import ensure_structure, run_system_scan
    from memory.storage.system import is_scan_done

    ensure_structure()
    if not is_scan_done():
        _logger.info("No system memory found — running initial scan")
        run_system_scan()
    else:
        _logger.info("System memory already exists — skipping scan")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s  %(name)-24s  %(levelname)-5s  %(message)s",
    )
    _register_tools()
    _init_memory_system()
    await _connect_mcp_servers()
    await _check_computer_use()
    await _check_local_llm()
    _logger.info(
        "Backend started — capabilities: %s, MCP servers: %s",
        available_capabilities(),
        mcp.connected_servers(),
    )
    yield
    await mcp.disconnect_all()


app = FastAPI(
    title="AP Personal AI Backend",
    description=(
        "AI-first decision architecture.\n\n"
        "Formula: Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )"
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Optional API key authentication
# ---------------------------------------------------------------------------

if settings.ap_api_key:
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import JSONResponse

    class _APIKeyMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            if request.url.path == "/health":
                return await call_next(request)
            auth = request.headers.get("Authorization", "")
            if auth == f"Bearer {settings.ap_api_key}":
                return await call_next(request)
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or missing API key. Set Authorization: Bearer <key>"},
            )

    app.add_middleware(_APIKeyMiddleware)
    _logger.info("API key authentication enabled (AP_API_KEY is set)")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.post("/process", response_model=PipelineTrace)
async def process_request(request: TaskRequest) -> PipelineTrace:
    """
    Run a user request through the full pipeline:
        understand → decide → constrain → execute → remember

    Returns the complete PipelineTrace so every intermediate step is
    inspectable from the frontend / mission control.
    """
    _validate_llm_provider_request(request)
    try:
        return await process(request)
    except Exception:
        _logger.exception("Unhandled error in /process")
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal pipeline error. Check server logs for details.",
                "task": request.user_input[:200],
            },
        )


@app.post("/process/stream")
async def process_request_stream(request: TaskRequest, http_request: Request = None):
    """
    SSE streaming version of /process.
    Emits events as each pipeline stage completes.
    """
    from fastapi.responses import StreamingResponse

    _validate_llm_provider_request(request)
    return StreamingResponse(
        process_stream(request, http_request=http_request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/ask", response_model=ExecutionResult)
async def ask(request: TaskRequest) -> ExecutionResult:
    """
    Convenience endpoint that returns only the final ExecutionResult,
    hiding pipeline internals from simple clients.
    """
    _validate_llm_provider_request(request)
    try:
        trace = await process(request)
        return trace.execution
    except Exception:
        _logger.exception("Unhandled error in /ask")
        from schemas import DecisionMode
        return ExecutionResult(
            success=False,
            output="An internal error occurred. Please try again or check server logs.",
            mode_used=DecisionMode.DIRECT,
            metadata={"error": True, "task": request.user_input[:200]},
        )


@app.get("/requests/{trace_id}/status")
async def request_status(trace_id: str) -> dict:
    """Poll for a completed pipeline trace (SSE reconnection fallback)."""
    import request_store
    result = request_store.get(trace_id)
    if result:
        return {"status": "completed", "trace": result}
    return {"status": "pending"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/capabilities")
async def capabilities() -> dict[str, list[str]]:
    from policy_loader import list_llm_provider_ids

    return {
        "available": available_capabilities(),
        "llm_providers": list_llm_provider_ids(),
        "mcp_connected": mcp.connected_servers(),
    }


@app.get("/projects")
async def list_projects() -> dict[str, list[str]]:
    """List available project names (subdirectories of the project root)."""
    from memory.mem_config import PROJECT_ROOT
    if not PROJECT_ROOT.exists():
        return {"projects": []}
    names = sorted(
        d.name for d in PROJECT_ROOT.iterdir() if d.is_dir()
    )
    return {"projects": names}


@app.get("/projects/{name}/sessions")
async def list_sessions(name: str) -> dict:
    """List sessions with IDs and display names, newest first."""
    import json as _json
    from memory.mem_config import project_dir

    pdir = project_dir(name)
    raw_dir = pdir / "chat_history" / "raw"
    if not raw_dir.exists():
        return {"sessions": []}

    meta_path = pdir / "session_meta.json"
    meta: dict[str, str] = {}
    if meta_path.exists():
        try:
            meta = _json.loads(meta_path.read_text())
        except Exception:
            pass

    files = [f for f in raw_dir.iterdir() if f.suffix == ".jsonl"]
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)

    return {
        "sessions": [
            {"id": f.stem, "name": meta.get(f.stem, "")}
            for f in files
        ],
    }


@app.post("/projects/{name}/sessions/{session_id}/attachments")
async def upload_session_attachments(
    name: str,
    session_id: str,
    files: list[UploadFile] = File(...),
) -> dict:
    """Multipart upload of chat attachments; files stored under project_dir and indexed."""
    from memory.mem_config import ensure_project, project_dir
    from memory.storage.project import add_attachment

    if any(x in session_id for x in ("/", "\\", "..")):
        raise HTTPException(status_code=400, detail="Invalid session_id")
    if not files:
        raise HTTPException(status_code=400, detail="No files")

    ensure_project(name)
    base_dir = project_dir(name) / "attachments" / "sessions" / session_id
    base_dir.mkdir(parents=True, exist_ok=True)

    saved: list[dict] = []
    for uf in files:
        aid = uuid.uuid4().hex
        raw_name = uf.filename or "file"
        safe = _safe_upload_basename(raw_name)
        stored_name = f"{aid}_{safe}"
        path = base_dir / stored_name
        data = await uf.read()
        path.write_bytes(data)
        mime = (uf.content_type or "").strip() or "application/octet-stream"
        rec = {
            "id": aid,
            "session_id": session_id,
            "original_filename": raw_name,
            "mime_type": mime,
            "size_bytes": len(data),
            "logical_key": f"attachments/sessions/{session_id}/{stored_name}",
            "storage_backend": "local",
        }
        add_attachment(rec, name)
        saved.append(rec)

    return {
        "attachment_ids": [r["id"] for r in saved],
        "attachments": [
            {
                "id": r["id"],
                "filename": r["original_filename"],
                "mime_type": r["mime_type"],
                "size_bytes": r["size_bytes"],
            }
            for r in saved
        ],
    }


@app.get("/projects/{name}/attachments")
async def list_project_attachments(
    name: str,
    session_id: str | None = None,
) -> dict:
    """List indexed chat uploads for a project (newest last in index → returned newest first)."""
    from memory.storage.project import get_attachments

    rows = get_attachments(name)
    if session_id:
        rows = [r for r in rows if r.get("session_id") == session_id]
    rows = list(reversed(rows))
    attachments = [
        {
            "id": str(r.get("id", "")),
            "session_id": str(r.get("session_id", "")),
            "original_filename": str(r.get("original_filename", "file")),
            "mime_type": str(r.get("mime_type", "")),
            "size_bytes": int(r.get("size_bytes", 0) or 0),
            "logical_key": str(r.get("logical_key", "")),
        }
        for r in rows
    ]
    return {"attachments": attachments}


# ---------------------------------------------------------------------------
# Supervisor endpoints (Phase 5)
# ---------------------------------------------------------------------------

@app.get("/supervisor/plans")
async def supervisor_list_plans(status: str | None = None) -> dict:
    """List all supervisor plans, optionally filtered by status."""
    from supervisor.store import list_plans
    return {"plans": list_plans(status)}


@app.get("/supervisor/plans/{plan_id}")
async def supervisor_get_plan(plan_id: str) -> dict:
    """Get a specific supervisor plan with full subtask details."""
    from supervisor.store import load_plan
    plan = load_plan(plan_id)
    if not plan:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Plan '{plan_id}' not found")
    return plan.model_dump()


@app.post("/supervisor/plans/{plan_id}/approve")
async def supervisor_approve_plan(plan_id: str) -> dict:
    """Explicitly approve a draft plan so it can be executed."""
    from supervisor.store import load_plan, save_plan

    plan = load_plan(plan_id)
    if not plan:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Plan '{plan_id}' not found")

    if plan.status != "draft":
        return {"message": f"Plan is already '{plan.status}', no approval needed.", "plan": plan.model_dump()}

    plan.status = "approved"
    save_plan(plan)
    return {"message": "Plan approved. You can now execute it.", "plan": plan.model_dump()}


@app.post("/supervisor/plans/{plan_id}/execute")
async def supervisor_execute_plan(plan_id: str) -> dict:
    """Execute a supervisor plan. Must be approved first if require_approval is on."""
    from policy_loader import PolicySupervisor
    from supervisor.store import load_plan, save_plan
    from supervisor.loop import run_plan

    plan = load_plan(plan_id)
    if not plan:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Plan '{plan_id}' not found")

    if plan.status in ("completed", "failed", "cancelled"):
        return {"error": f"Plan already finished (status: {plan.status})", "plan": plan.model_dump()}

    if plan.status == "draft" and PolicySupervisor.require_approval:
        return {
            "error": "Plan requires explicit approval before execution.",
            "hint": f"POST /supervisor/plans/{plan_id}/approve first.",
            "plan": plan.model_dump(),
        }

    if plan.status == "draft":
        plan.status = "approved"
        save_plan(plan)

    trace = await run_plan(plan)
    return trace.model_dump()


@app.get("/supervisor/plans/{plan_id}/stream")
async def supervisor_stream_plan(plan_id: str):
    """SSE endpoint — stream live progress events for a running plan."""
    import asyncio
    from fastapi.responses import StreamingResponse
    from supervisor.events import subscribe, unsubscribe, format_sse

    q = subscribe(plan_id)

    async def event_generator():
        try:
            while True:
                try:
                    event = await asyncio.wait_for(q.get(), timeout=30.0)
                    yield format_sse(event)
                    if event.get("event") == "plan_status" and event.get("status") in (
                        "completed", "failed", "cancelled",
                    ):
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            unsubscribe(plan_id, q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/supervisor/plans/{plan_id}/log")
async def supervisor_get_log(plan_id: str) -> dict:
    """Get execution log for a supervisor plan."""
    from supervisor.store import get_log
    return {"plan_id": plan_id, "entries": get_log(plan_id)}


@app.delete("/supervisor/plans/{plan_id}")
async def supervisor_delete_plan(plan_id: str) -> dict:
    """Delete a supervisor plan and its execution log."""
    from fastapi import HTTPException
    from supervisor.store import delete_plan

    if not delete_plan(plan_id):
        raise HTTPException(status_code=404, detail=f"Plan '{plan_id}' not found")
    return {"deleted": plan_id}


@app.post("/supervisor/plans/{plan_id}/rewrite")
async def supervisor_rewrite_plan(plan_id: str) -> dict:
    """Re-run the planner on an existing plan's goal, replacing its subtasks."""
    from fastapi import HTTPException
    from supervisor.store import load_plan, save_plan
    from supervisor.planner import decompose

    old = load_plan(plan_id)
    if not old:
        raise HTTPException(status_code=404, detail=f"Plan '{plan_id}' not found")

    new_plan = await decompose(
        goal=old.goal,
        why=old.why,
        done=old.done,
        project_dir=old.project_dir,
    )
    old.subtasks = new_plan.subtasks
    old.stack = new_plan.stack or old.stack
    old.status = "draft"
    old.current_step_index = 0
    old.total_iterations = 0
    save_plan(old)
    return old.model_dump()


# ---------------------------------------------------------------------------
# Obsidian session grant
# ---------------------------------------------------------------------------

@app.post("/obsidian/grant-session")
async def obsidian_grant_session(body: dict) -> dict:
    """Grant obsidian write access for a session after user confirmation."""
    from executor import grant_obsidian_session
    sid = body.get("session_id", "")
    if not sid:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="session_id required")
    grant_obsidian_session(sid)
    return {"granted": True, "session_id": sid}


@app.get("/obsidian/today")
async def obsidian_get_today() -> dict:
    """Today's tasks from the vault (read-only)."""
    from tools.obsidian.tasks import tool_read_tasks

    return await tool_read_tasks(filter="today")


@app.get("/obsidian/lists/{list_name}")
async def obsidian_get_list(list_name: str) -> dict:
    """Read a named shopping/checklist file (read-only)."""
    from tools.obsidian.lists import tool_list_read

    return await tool_list_read(list_name=list_name)


@app.get("/obsidian/calendar")
async def obsidian_get_calendar(
    start: str = "",
    end: str = "",
) -> dict:
    """Tasks with dates in range for month/week views (read-only).

    Query params: start=YYYY-MM-DD, end=YYYY-MM-DD (optional; default = current month).
    """
    from datetime import date as date_cls

    from tools.obsidian.calendar import calendar_month_bounds, collect_calendar_events

    try:
        if not (start or "").strip():
            s, e = calendar_month_bounds(date_cls.today())
        else:
            s = date_cls.fromisoformat(start.strip())
            if not (end or "").strip():
                s, e = calendar_month_bounds(s)
            else:
                e = date_cls.fromisoformat(end.strip())
    except ValueError:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="Invalid start or end date (use YYYY-MM-DD)")

    return collect_calendar_events(s, e)


@app.get("/obsidian/inbox")
async def obsidian_get_inbox(limit: int = 40) -> dict:
    """List recent inbox capture files (read-only)."""
    from tools.obsidian.vault import _get_config, tool_list_folder

    cfg = _get_config()
    inbox = cfg.get("inbox_folder", "Inbox")
    r = await tool_list_folder(folder=inbox)
    if not r.get("success"):
        return r
    entries = r.get("result") or []
    files = [e for e in entries if e.get("type") == "file" and str(e.get("name", "")).endswith(".md")]
    files.sort(key=lambda x: str(x.get("name", "")), reverse=True)
    return {
        "success": True,
        "folder": inbox,
        "files": files[: max(1, min(limit, 100))],
        "error": None,
    }


# ---------------------------------------------------------------------------
# Session endpoints
# ---------------------------------------------------------------------------

@app.get("/projects/{name}/sessions/{session_id}/history")
async def get_session_history(
    name: str, session_id: str, limit: int = 50,
) -> dict:
    """Return chat history entries for a session."""
    from memory.storage.project import get_raw_chat
    entries = get_raw_chat(session_id, project=name)
    trimmed = entries[-limit:] if len(entries) > limit else entries
    return {
        "session_id": session_id,
        "project": name,
        "total": len(entries),
        "entries": [
            {
                "user_input": e.get("user_input", ""),
                "ai_output": e.get("ai_output", ""),
                "mode": e.get("mode", ""),
                "capability": e.get("capability"),
                "confidence": e.get("confidence", 0),
                "timestamp": e.get("timestamp", ""),
            }
            for e in trimmed
        ],
    }


# ---------------------------------------------------------------------------
# Project + session management endpoints
# ---------------------------------------------------------------------------

PROTECTED_PROJECT = "AP OS-main"


@app.delete("/projects/{name}/sessions/{session_id}")
async def delete_session(name: str, session_id: str) -> dict:
    """Delete a single session (raw log + compact summary + metadata entry)."""
    import json as _json
    from memory.mem_config import project_dir

    pdir = project_dir(name)
    deleted: list[str] = []

    for sub in (
        f"chat_history/raw/{session_id}.jsonl",
        f"chat_history/compact/{session_id}.md",
        f"chat_history/compact/{session_id}.cursor.json",
    ):
        path = pdir / sub
        if path.exists():
            path.unlink()
            deleted.append(sub)

    meta_path = pdir / "session_meta.json"
    if meta_path.exists():
        try:
            meta = _json.loads(meta_path.read_text())
            if session_id in meta:
                del meta[session_id]
                meta_path.write_text(_json.dumps(meta, indent=2))
        except Exception:
            pass

    return {"deleted": deleted, "session_id": session_id, "project": name}


@app.patch("/projects/{name}/sessions/{session_id}")
async def rename_session(name: str, session_id: str, body: dict) -> dict:
    """Rename a session (set its display name in session_meta.json)."""
    import json as _json
    from fastapi import HTTPException
    from memory.mem_config import project_dir

    new_name = (body.get("name") or "").strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="Name cannot be empty")

    pdir = project_dir(name)
    raw_file = pdir / "chat_history" / "raw" / f"{session_id}.jsonl"
    if not raw_file.exists():
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")

    meta_path = pdir / "session_meta.json"
    meta: dict[str, str] = {}
    if meta_path.exists():
        try:
            meta = _json.loads(meta_path.read_text())
        except Exception:
            pass

    meta[session_id] = new_name
    meta_path.write_text(_json.dumps(meta, indent=2))

    return {"session_id": session_id, "name": new_name, "project": name}


@app.post("/projects")
async def create_project(body: dict) -> dict:
    """Create a new project with the standard directory structure."""
    from fastapi import HTTPException
    from memory.mem_config import ensure_project, project_dir

    name = (body.get("name") or "").strip()
    if not name or "/" in name or "\\" in name:
        raise HTTPException(status_code=400, detail="Invalid project name")

    ensure_project(name)
    return {"created": name, "path": str(project_dir(name))}


@app.get("/projects/{name}/info")
async def project_info(name: str) -> dict:
    """Return metadata about a project (session count, protected status)."""
    from memory.mem_config import project_dir

    pdir = project_dir(name)
    raw_dir = pdir / "chat_history" / "raw"
    session_count = 0
    if raw_dir.exists():
        session_count = sum(1 for f in raw_dir.iterdir() if f.suffix == ".jsonl")

    return {
        "name": name,
        "protected": name == PROTECTED_PROJECT,
        "session_count": session_count,
    }


@app.get("/projects/{name}/tool-scope")
async def get_project_tool_scope(name: str) -> dict:
    """List capabilities and per-project denylist for the Tools UI."""
    from fastapi import HTTPException
    from memory.mem_config import project_dir
    from memory.storage.tool_scope import load_disabled_capabilities
    from rules import default_capabilities
    from tool_router import available_capabilities, load_registry_metadata

    pdir = project_dir(name)
    if not pdir.exists():
        raise HTTPException(status_code=404, detail=f"Project '{name}' not found")

    registry_path = Path(__file__).resolve().parent / "tool_registry.json"
    by_cap: dict[str, dict] = {}
    for entry in load_registry_metadata(registry_path):
        cap = entry.get("capability")
        if isinstance(cap, str) and cap:
            by_cap[cap] = entry

    disabled = load_disabled_capabilities(name)
    tools: list[dict] = []
    for cap in sorted(available_capabilities()):
        meta = by_cap.get(cap, {})
        reg_en = bool(meta.get("enabled", True))
        pol_en = default_capabilities.is_available(cap)
        desc = meta.get("description") if isinstance(meta.get("description"), str) else ""
        tools.append(
            {
                "capability": cap,
                "description": desc[:800] if desc else "",
                "registry_enabled": reg_en,
                "policy_enabled": pol_en,
                "project_disabled": cap in disabled,
                "ui_locked": (not reg_en) or (not pol_en),
            }
        )
    return {
        "project": name,
        "disabled_capabilities": sorted(disabled),
        "tools": tools,
    }


@app.patch("/projects/{name}/tool-scope")
async def patch_project_tool_scope(name: str, body: dict) -> dict:
    """Replace project capability denylist."""
    from fastapi import HTTPException
    from memory.mem_config import project_dir
    from memory.storage.tool_scope import save_tool_scope
    from tool_router import available_capabilities

    pdir = project_dir(name)
    if not pdir.exists():
        raise HTTPException(status_code=404, detail=f"Project '{name}' not found")

    raw = body.get("disabled_capabilities")
    if not isinstance(raw, list):
        raise HTTPException(
            status_code=400, detail="disabled_capabilities must be a list of strings",
        )
    known = frozenset(available_capabilities())
    normalized: set[str] = set()
    for x in raw:
        if not isinstance(x, str) or not x.strip():
            raise HTTPException(
                status_code=400, detail="disabled_capabilities must be non-empty strings",
            )
        s = x.strip()
        if s not in known:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown capability: {s}",
            )
        normalized.add(s)
    ordered = sorted(normalized)
    save_tool_scope(name, ordered)
    return {"project": name, "disabled_capabilities": ordered}


@app.get("/infra/status")
async def read_infra_status() -> dict:
    """MCP, local LLM reachability, Discord bridge process (best-effort)."""
    import infra_status as infra

    return await infra.collect_infra_status()


@app.post("/infra/start/discord")
async def start_discord_bridge_endpoint() -> dict:
    """Spawn Discord bridge in background when AP_ALLOW_PROCESS_CONTROL=1 (local dev)."""
    from infra_launch import start_discord_bridge

    return start_discord_bridge()


@app.delete("/projects/{name}")
async def delete_project(name: str, confirm: str = "") -> dict:
    """Delete an entire project and all its data. Requires ?confirm=<project_name>."""
    import shutil
    from fastapi import HTTPException
    from memory.mem_config import project_dir

    if name == PROTECTED_PROJECT:
        raise HTTPException(
            status_code=400,
            detail=f"'{PROTECTED_PROJECT}' is protected and cannot be deleted.",
        )

    if confirm != name:
        raise HTTPException(
            status_code=400,
            detail=f"Confirmation required. Pass ?confirm={name}",
        )

    pdir = project_dir(name)
    if not pdir.exists():
        raise HTTPException(status_code=404, detail=f"Project '{name}' not found")

    shutil.rmtree(pdir)
    return {"deleted": name}
