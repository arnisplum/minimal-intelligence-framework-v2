#!/usr/bin/env python3
"""Integration checks for llm_provider=qwen36: full brain.process + agent loop with tools.

Run from anywhere:
  cd backend && .venv/bin/python scripts/test_qwen36_pipeline.py

Requires DASHSCOPE_API_KEY and policy llm_providers.qwen36. Uses cwd backend for .env.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def _register_tools() -> None:
    """Same as main.py — required for agent_loop tool schemas."""
    import importlib
    import pkgutil

    import tools as tools_package

    for module_info in pkgutil.iter_modules(tools_package.__path__):
        importlib.import_module(f"tools.{module_info.name}")


async def main() -> int:
    from config import settings
    from constraint import constrain
    from llm_client import llm_provider_scope
    from agent_loop import run
    from brain import process
    from schemas import DecisionMode, DecisionResult, FormulaContext, TaskRequest

    if not settings.dashscope_api_key.strip():
        print("SKIP: DASHSCOPE_API_KEY empty")
        return 2

    _register_tools()

    # --- Test 1: full pipeline (decision JSON + executor) ---
    print("=== Test 1: process() qwen36 (short answer) ===")
    t1 = TaskRequest(
        user_input="Reply with only the integer: 47 + 89 = ?",
        session_id="qwen36-pipe-t1",
        project="default",
        llm_provider="qwen36",
    )
    tr1 = await process(t1)
    out1 = (tr1.execution.output or "").replace(" ", "").replace(",", "")
    print(
        "decision", tr1.decision.mode.value,
        "exec_mode", tr1.execution.mode_used.value,
        "success", tr1.execution.success,
    )
    print("output:", (tr1.execution.output or "")[:300])
    if not tr1.execution.success:
        print("FAIL test1 execution")
        return 1
    if "136" not in out1:
        print("WARN: expected 136 in output; continuing")

    # --- Test 2: agent loop — multi-step tool round-trips ---
    print("\n=== Test 2: agent_loop.run() qwen36 (system.context, multi-iteration) ===")
    ctx = FormulaContext(
        task=(
            "Use tools in sequence. (1) Call system.context with tool_args {}. "
            "(2) From the tool result, extract the AP / codebase root path if present. "
            "(3) Reply with exactly two lines: Line1: TOOL_OK or TOOL_FAIL. "
            "Line2: the path string or NONE."
        ),
        agent_mode=True,
        session_id="qwen36-agent-t2",
        trace_id="qwen36-agent",
    )
    decision = DecisionResult(
        mode=DecisionMode.AGENT,
        needs_external_data=True,
        intent_summary="Multi-step agent test",
        reason="Integration test",
        preferred_capability=None,
        confidence=0.9,
    )
    constraint = constrain(decision, agent_mode=True, user_input=ctx.task)
    if not constraint.allowed:
        print("FAIL: agent constraint blocked:", constraint.reason)
        return 1

    req_scope = TaskRequest(
        user_input=ctx.task,
        llm_provider="qwen36",
        agent_mode=True,
        session_id=ctx.session_id,
    )
    with llm_provider_scope(req_scope):
        ar = await run(ctx, decision, constraint, channel=None)

    print("success", ar.success, "mode", ar.mode_used.value)
    if ar.metadata:
        print(
            "agent_meta iterations",
            ar.metadata.get("iterations"),
            "tool_calls",
            ar.metadata.get("total_tool_calls"),
        )
    print("output:\n", (ar.output or "")[:600])
    if not ar.success:
        print("FAIL test2 agent loop")
        return 1
    if "TOOL_" not in (ar.output or ""):
        print("WARN: expected TOOL_OK/TOOL_FAIL in output")

    print("\nOK — qwen36 pipeline + agent loop finished")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
