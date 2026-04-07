"""
AP Memory System — modular memory for decision-driven intelligence.

Public API:
    retrieve_relevant_memory  — build M_relevant for the decision layer
    update_task_frame         — update ephemeral task context
    observe_and_process       — feed pipeline results into the memory engine
    run_system_scan           — scan environment and build system memory
    ensure_structure          — create directory tree on first run
"""

from memory.retrieval.retriever import retrieve as retrieve_relevant_memory
from memory.storage.project import update_task_frame
from memory.engine.pipeline import observe_and_process
from memory.storage.system import run_scan as run_system_scan
from memory.mem_config import ensure_structure

__all__ = [
    "retrieve_relevant_memory",
    "update_task_frame",
    "observe_and_process",
    "run_system_scan",
    "ensure_structure",
]
