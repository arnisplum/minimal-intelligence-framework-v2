"""
Test project_doc.py — generate, update, and finalize project.md.

No LLM calls needed. Tests the markdown generation and manipulation logic.
"""

import sys
import os
import tempfile
import shutil

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from schemas import ExecutionPlan, SubTask
from supervisor.project_doc import (
    generate_project_md,
    ensure_project_md,
    update_step_in_md,
    write_final_summary,
)

def make_test_plan(project_dir: str) -> ExecutionPlan:
    return ExecutionPlan(
        plan_id="test-20260403-120000-abc123",
        goal="Build a minimal FastAPI hello world",
        why="Test the supervisor pipeline end-to-end",
        done="A working main.py with one GET endpoint returning JSON",
        project_dir=project_dir,
        stack="Python 3, FastAPI",
        subtasks=[
            SubTask(
                id="step_1",
                description="Generate main.py code",
                worker="llm",
                worker_args={"prompt": "Write a FastAPI hello world"},
                done_criteria="Python code returned",
                depends_on=[],
            ),
            SubTask(
                id="step_2",
                description="Write main.py to disk",
                worker="filesystem",
                worker_args={"action": "write", "path": f"{project_dir}/main.py", "content": ""},
                done_criteria="File exists on disk",
                depends_on=["step_1"],
            ),
            SubTask(
                id="step_3",
                description="Run syntax check",
                worker="terminal",
                worker_args={"command": "python -c 'import ast; ast.parse(open(\"main.py\").read())'"},
                done_criteria="No syntax errors",
                depends_on=["step_2"],
            ),
        ],
        status="draft",
        created_at="2026-04-03T12:00:00+00:00",
        updated_at="2026-04-03T12:00:00+00:00",
    )


def test_generate():
    """Test initial project.md generation from a plan."""
    tmp = tempfile.mkdtemp(prefix="ap_test_")
    try:
        plan = make_test_plan(tmp)
        content = generate_project_md(plan)

        assert "Build a minimal FastAPI hello world" in content
        assert "## Purpose" in content
        assert "## Goal" in content
        assert "## Stack" in content
        assert "Python 3, FastAPI" in content
        assert "<!-- step_1 -->" in content
        assert "<!-- step_2 -->" in content
        assert "<!-- step_3 -->" in content
        assert "- Status: pending" in content
        assert "- Worker: llm" in content
        assert "- Worker: filesystem" in content
        assert "Depends on: step_1" in content
        assert "## Notes" in content
        assert "## Changes from original plan" in content

        print("[PASS] generate_project_md — all markers and sections present")
    finally:
        shutil.rmtree(tmp)


def test_ensure_creates_file():
    """Test ensure_project_md creates the file when missing."""
    tmp = tempfile.mkdtemp(prefix="ap_test_")
    try:
        plan = make_test_plan(tmp)
        md_path = os.path.join(tmp, "project.md")

        assert not os.path.exists(md_path)
        ensure_project_md(plan)
        assert os.path.exists(md_path)

        content = open(md_path).read()
        assert "<!-- step_1 -->" in content

        size_before = os.path.getsize(md_path)
        ensure_project_md(plan)
        size_after = os.path.getsize(md_path)
        assert size_before == size_after, "ensure_project_md should not overwrite existing"

        print("[PASS] ensure_project_md — creates file, skips if exists")
    finally:
        shutil.rmtree(tmp)


def test_ensure_skips_without_project_dir():
    """Test ensure_project_md does nothing when project_dir is empty."""
    plan = make_test_plan("")
    ensure_project_md(plan)
    print("[PASS] ensure_project_md — no-op when project_dir empty")


def test_update_step():
    """Test updating a step status in project.md."""
    tmp = tempfile.mkdtemp(prefix="ap_test_")
    try:
        plan = make_test_plan(tmp)
        ensure_project_md(plan)

        step_1 = plan.subtasks[0]
        step_1.status = "passed"
        step_1.result = "Generated FastAPI code successfully"
        update_step_in_md(tmp, step_1, "passed")

        content = open(os.path.join(tmp, "project.md")).read()
        marker_pos = content.find("<!-- step_1 -->")
        next_marker = content.find("<!-- step_2 -->")
        step_1_section = content[marker_pos:next_marker]

        assert "done" in step_1_section, f"Step 1 should show 'done', got:\n{step_1_section}"

        step_2 = plan.subtasks[1]
        step_2.status = "failed"
        step_2.error = "ENOENT: directory not found"
        update_step_in_md(tmp, step_2, "failed")

        content = open(os.path.join(tmp, "project.md")).read()
        marker_pos = content.find("<!-- step_2 -->")
        next_marker = content.find("<!-- step_3 -->")
        step_2_section = content[marker_pos:next_marker]

        assert "FAILED" in step_2_section, f"Step 2 should show 'FAILED', got:\n{step_2_section}"
        assert "ENOENT" in step_2_section, f"Step 2 should show error, got:\n{step_2_section}"

        print("[PASS] update_step_in_md — step status and notes updated correctly")
    finally:
        shutil.rmtree(tmp)


def test_final_summary():
    """Test appending final summary."""
    tmp = tempfile.mkdtemp(prefix="ap_test_")
    try:
        plan = make_test_plan(tmp)
        ensure_project_md(plan)

        plan.subtasks[0].status = "passed"
        plan.subtasks[1].status = "passed"
        plan.subtasks[2].status = "failed"
        plan.status = "failed"
        plan.total_iterations = 5

        write_final_summary(tmp, plan)

        content = open(os.path.join(tmp, "project.md")).read()
        assert "## Execution Summary" in content
        assert "**Status:** failed" in content
        assert "**Steps completed:** 2/3" in content
        assert "**Total iterations:** 5" in content

        print("[PASS] write_final_summary — summary section appended")
    finally:
        shutil.rmtree(tmp)


def test_full_lifecycle():
    """Test the complete lifecycle: create → update steps → finalize."""
    tmp = tempfile.mkdtemp(prefix="ap_test_")
    try:
        plan = make_test_plan(tmp)
        ensure_project_md(plan)

        for st in plan.subtasks:
            st.status = "passed"
            st.result = f"Step {st.id} completed"
            update_step_in_md(tmp, st, "passed")

        plan.status = "completed"
        plan.total_iterations = 3
        write_final_summary(tmp, plan)

        content = open(os.path.join(tmp, "project.md")).read()

        assert content.count("done") == 3, "All 3 steps should be 'done'"
        assert "## Execution Summary" in content
        assert "**Status:** completed" in content
        assert "**Steps completed:** 3/3" in content

        print("[PASS] full_lifecycle — create → update all → finalize")
        print("\n--- Final project.md ---")
        print(content)
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    test_generate()
    test_ensure_creates_file()
    test_ensure_skips_without_project_dir()
    test_update_step()
    test_final_summary()
    test_full_lifecycle()
    print("\n✅ All project_doc tests passed!")
