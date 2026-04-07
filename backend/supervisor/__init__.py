"""
Supervisor — autonomous multi-step task execution (Phase 5).

AP decomposes complex goals into subtasks, executes them through workers,
verifies each result, and iterates until Done(D) is satisfied.

    Plan → Execute → Verify → Adjust → Repeat

The planner and executor use SEPARATE LLM contexts (AI-Q pattern)
to prevent context pollution between planning and execution.
"""

from supervisor.planner import decompose  # noqa: F401
from supervisor.loop import run_plan  # noqa: F401
from supervisor.store import save_plan, load_plan, list_plans  # noqa: F401
from supervisor.project_doc import (  # noqa: F401
    ensure_project_md,
    update_step_in_md,
    write_final_summary,
)
