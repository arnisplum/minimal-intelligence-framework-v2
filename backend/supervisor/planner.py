"""
Planner — GPT decomposes a high-level goal into an ExecutionPlan.

The planner LLM call is SEPARATE from execution calls (AI-Q pattern).
Planning tokens never pollute executor context.

    decompose(goal, why, done) → ExecutionPlan
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from schemas import ExecutionPlan, SubTask

logger = logging.getLogger(__name__)


def _build_planner_client():
    from llm_client import get_client

    return get_client()


def _planner_model_id() -> str:
    from llm_client import effective_planner_model

    return effective_planner_model()


def _get_planner_prompt() -> str:
    from policy_loader import PolicyPrompts
    return PolicyPrompts.planner_system


def _parse_plan_json(raw: str) -> dict:
    """Extract JSON from LLM response, handling markdown fences."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = [ln for ln in lines if not ln.strip().startswith("```")]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        if start == -1:
            raise
        decoder = json.JSONDecoder()
        obj, _ = decoder.raw_decode(text, start)
        return obj


async def decompose(
    goal: str,
    why: str = "",
    done: str = "",
    memory_context: str = "",
    project_dir: str = "",
    tracker=None,
    recent_turns: list[dict] | None = None,
) -> ExecutionPlan:
    """
    Ask GPT to decompose a high-level goal into subtasks.

    Returns a fully structured ExecutionPlan ready for the supervisor loop.
    """
    from policy_loader import PolicySupervisor

    client = _build_planner_client()
    system_prompt = _get_planner_prompt()

    user_message_parts = [f"## Goal\n{goal}"]
    if why:
        user_message_parts.append(f"## Why\n{why}")
    if done:
        user_message_parts.append(f"## Definition of Done\n{done}")
    if memory_context:
        user_message_parts.append(f"## Context\n{memory_context}")

    if project_dir:
        user_message_parts.append(f"## Project Directory\n{project_dir}")

    if recent_turns:
        lines = []
        for t in recent_turns[-5:]:
            user = t.get("user_input", "")
            ai = t.get("ai_output", "")[:400]
            lines.append(f"User: {user}\nAP: {ai}")
        user_message_parts.append(f"## Recent conversation\n" + "\n---\n".join(lines))

    spec_context = _read_existing_specs(project_dir) if project_dir else ""
    if spec_context:
        user_message_parts.append(f"## Existing project spec\n{spec_context}")

    user_message_parts.append(
        f"\nConstraints: maximum {PolicySupervisor.max_subtasks} subtasks."
    )

    model_id = _planner_model_id()
    response = await client.chat.completions.create(
        model=model_id,
        temperature=0.2,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_message_parts)},
        ],
        response_format={"type": "json_object"},
    )

    if tracker and response.usage:
        tracker.record(response.usage, model=model_id, label="planner_decompose")

    raw = response.choices[0].message.content or "{}"
    data = _parse_plan_json(raw)

    now = datetime.now(timezone.utc).isoformat()
    plan_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]

    subtasks = []
    for st in data.get("subtasks", []):
        subtasks.append(SubTask(
            id=st.get("id", f"step_{len(subtasks) + 1}"),
            description=st.get("description", ""),
            worker=st.get("worker", "llm"),
            worker_args=st.get("worker_args", {}),
            done_criteria=st.get("done_criteria", ""),
            depends_on=st.get("depends_on", []),
        ))

    max_allowed = PolicySupervisor.max_subtasks
    if len(subtasks) > max_allowed:
        logger.warning(
            "Planner generated %d subtasks, trimming to %d",
            len(subtasks), max_allowed,
        )
        subtasks = subtasks[:max_allowed]

    resolved_dir = project_dir or data.get("project_dir", "")
    if not resolved_dir:
        resolved_dir = _detect_project_dir(subtasks)

    plan = ExecutionPlan(
        plan_id=plan_id,
        goal=data.get("goal", goal),
        why=data.get("why", why),
        done=data.get("done", done),
        subtasks=subtasks,
        status="draft",
        project_dir=resolved_dir,
        stack=data.get("stack", ""),
        created_at=now,
        updated_at=now,
    )

    logger.info(
        "Plan decomposed: %s — %d subtasks, project_dir=%s, done=%s",
        plan_id, len(subtasks), plan.project_dir, plan.done[:80],
    )
    return plan


def _detect_project_dir(subtasks: list[SubTask]) -> str:
    """Infer project_dir from filesystem paths in subtask worker_args."""
    paths: list[str] = []
    for st in subtasks:
        if st.worker == "filesystem":
            p = st.worker_args.get("path", "")
            if p and os.path.isabs(p):
                paths.append(p)
        elif st.worker == "terminal":
            wd = st.worker_args.get("working_dir", "")
            if wd and os.path.isabs(wd):
                paths.append(wd)

    if not paths:
        return ""

    dirs = [os.path.dirname(p) if _looks_like_file(p) else p for p in paths]
    return os.path.commonpath(dirs) if dirs else ""


def _looks_like_file(path: str) -> bool:
    """Heuristic: path is a file if it has an extension or is an existing file."""
    if os.path.isfile(path):
        return True
    _, ext = os.path.splitext(path)
    return bool(ext)


def _read_existing_specs(project_dir: str) -> str:
    """Read project.md or other .md spec files from an existing project dir."""
    d = Path(project_dir)
    if not d.is_dir():
        return ""

    spec_files: list[Path] = []
    project_md = d / "project.md"
    if project_md.exists():
        spec_files.append(project_md)

    for md in sorted(d.glob("*.md")):
        if md not in spec_files and md.stat().st_size < 50_000:
            spec_files.append(md)
        if len(spec_files) >= 3:
            break

    if not spec_files:
        return ""

    parts: list[str] = []
    for f in spec_files:
        content = f.read_text(encoding="utf-8", errors="replace")[:8000]
        parts.append(f"### {f.name}\n{content}")

    logger.info("Read %d spec file(s) from %s", len(spec_files), project_dir)
    return "\n\n---\n\n".join(parts)


async def replan(
    plan: "ExecutionPlan",
    failed_step: "SubTask",
    completed_results: list[dict[str, str]],
    error_reason: str,
    tracker=None,
) -> list["SubTask"]:
    """Generate replacement subtasks after a step failure.

    Calls the LLM with the original goal, completed results, and the
    failure context.  Returns new SubTask objects to replace all remaining
    pending subtasks, or an empty list if the goal is unachievable.
    """
    from policy_loader import PolicySupervisor

    client = _build_planner_client()
    replan_prompt = _load_replan_prompt()

    completed_summary = "\n".join(
        f"- [{r['id']}] {r['description']}: {r.get('result', '(no output)')[:200]}"
        for r in completed_results
    ) or "(no steps completed yet)"

    user_parts = [
        f"## Original Goal\n{plan.goal}",
        f"## Definition of Done\n{plan.done}",
        f"## Completed Steps\n{completed_summary}",
        f"## Failed Step\nID: {failed_step.id}\nDescription: {failed_step.description}\n"
        f"Worker: {failed_step.worker}\nError: {error_reason}",
        f"\nConstraints: maximum {PolicySupervisor.max_subtasks} new subtasks.",
    ]

    model_id = _planner_model_id()
    response = await client.chat.completions.create(
        model=model_id,
        temperature=0.2,
        messages=[
            {"role": "system", "content": replan_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ],
        response_format={"type": "json_object"},
    )

    if tracker and response.usage:
        tracker.record(response.usage, model=model_id, label="planner_replan")

    raw = response.choices[0].message.content or "{}"
    data = _parse_plan_json(raw)

    new_subtasks: list[SubTask] = []
    for st in data.get("subtasks", []):
        new_subtasks.append(SubTask(
            id=st.get("id", f"replan_step_{len(new_subtasks) + 1}"),
            description=st.get("description", ""),
            worker=st.get("worker", "llm"),
            worker_args=st.get("worker_args", {}),
            done_criteria=st.get("done_criteria", ""),
            depends_on=st.get("depends_on", []),
        ))

    max_allowed = PolicySupervisor.max_subtasks
    if len(new_subtasks) > max_allowed:
        new_subtasks = new_subtasks[:max_allowed]

    reason = data.get("reason", "")
    logger.info(
        "Replan generated %d new subtasks after failure of %s — reason: %s",
        len(new_subtasks), failed_step.id, reason[:120],
    )
    return new_subtasks


async def replan_recovery(
    plan: "ExecutionPlan",
    failed_step: "SubTask",
    completed_results: list[dict[str, str]],
    error_reason: str,
    inferred_paths: list[str],
    verify_command: str | None,
    tracker=None,
) -> list["SubTask"]:
    """Recovery replan: fix artifact + re-run verification (recoverable terminal failures)."""
    from policy_loader import PolicySupervisor

    client = _build_planner_client()
    system_prompt = _load_replan_recover_prompt()

    completed_summary = "\n".join(
        f"- [{r['id']}] {r['description']}: {r.get('result', '(no output)')[:200]}"
        for r in completed_results
    ) or "(no steps completed yet)"

    paths_line = ", ".join(inferred_paths) if inferred_paths else "(none inferred — infer from error)"
    verify_line = verify_command or "(repeat the failed verification command from context)"

    user_parts = [
        f"## Original Goal\n{plan.goal}",
        f"## Definition of Done\n{plan.done}",
        f"## Completed Steps\n{completed_summary}",
        f"## Failed Step\nID: {failed_step.id}\nDescription: {failed_step.description}\n"
        f"Worker: {failed_step.worker}\nCommand: "
        f"{failed_step.worker_args.get('command', '')!r}\n\n## Error output\n{error_reason}",
        f"## Paths to fix (hints)\n{paths_line}",
        f"## Verification command to run after fix\n{verify_line}",
        f"\nConstraints: maximum {min(6, PolicySupervisor.max_subtasks)} new subtasks.",
    ]

    model_id = _planner_model_id()
    response = await client.chat.completions.create(
        model=model_id,
        temperature=0.1,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ],
        response_format={"type": "json_object"},
    )

    if tracker and response.usage:
        tracker.record(response.usage, model=model_id, label="planner_replan_recovery")

    raw = response.choices[0].message.content or "{}"
    data = _parse_plan_json(raw)

    new_subtasks: list[SubTask] = []
    for st in data.get("subtasks", []):
        new_subtasks.append(SubTask(
            id=st.get("id", f"recover_step_{len(new_subtasks) + 1}"),
            description=st.get("description", ""),
            worker=st.get("worker", "llm"),
            worker_args=st.get("worker_args", {}),
            done_criteria=st.get("done_criteria", ""),
            depends_on=st.get("depends_on", []),
        ))

    max_allowed = min(6, PolicySupervisor.max_subtasks)
    if len(new_subtasks) > max_allowed:
        new_subtasks = new_subtasks[:max_allowed]

    reason = data.get("reason", "")
    logger.info(
        "Recovery replan generated %d subtasks after %s — %s",
        len(new_subtasks), failed_step.id, reason[:120],
    )
    return new_subtasks


def _load_replan_prompt() -> str:
    """Load the replan system prompt from prompts/replan_context.md."""
    path = Path(__file__).parent.parent / "prompts" / "replan_context.md"
    if not path.exists():
        return "Generate replacement subtasks after a step failure. Return JSON with a subtasks array."
    return path.read_text(encoding="utf-8").strip()


def _load_replan_recover_prompt() -> str:
    path = Path(__file__).parent.parent / "prompts" / "replan_recover.md"
    if not path.exists():
        return (
            "Generate fix+re-verify subtasks after a recoverable failure. "
            "Return JSON with subtasks array."
        )
    return path.read_text(encoding="utf-8").strip()


def _load_milestone_checkpoint_prompt() -> str:
    path = Path(__file__).parent.parent / "prompts" / "supervisor_milestone.md"
    if not path.exists():
        return (
            "Sanity-check remaining plan steps. Return JSON action=continue or "
            "action=replan with subtasks."
        )
    return path.read_text(encoding="utf-8").strip()


def _load_discovery_checkpoint_prompt() -> str:
    """Load the discovery checkpoint prompt from prompts/discovery_checkpoint.md."""
    path = Path(__file__).parent.parent / "prompts" / "discovery_checkpoint.md"
    if not path.exists():
        return (
            "Evaluate whether the remaining planned steps still make sense "
            "given the discovery results. Return JSON with action=continue or action=replan."
        )
    return path.read_text(encoding="utf-8").strip()


async def checkpoint_discovery(
    plan: ExecutionPlan,
    discovery_results: list[dict[str, str]],
    remaining_steps: list[SubTask],
    tracker=None,
) -> list[SubTask] | None:
    """Evaluate whether remaining steps are still valid after discovery.

    Called once after discovery steps finish and before implementation begins.
    Returns None if the plan is fine, or a list of replacement SubTask objects
    if the remaining steps need adjustment.
    """
    from policy_loader import PolicySupervisor

    client = _build_planner_client()
    system_prompt = _load_discovery_checkpoint_prompt()

    discovery_summary = "\n".join(
        f"- [{r['id']}] {r.get('description', '')}: {r.get('result', '(no output)')[:300]}"
        for r in discovery_results
    ) or "(no discovery results)"

    remaining_summary = "\n".join(
        f"- [{st.id}] worker={st.worker} — {st.description}"
        for st in remaining_steps
    ) or "(no remaining steps)"

    user_parts = [
        f"## Original Goal\n{plan.goal}",
        f"## Definition of Done\n{plan.done}",
        f"## Stack\n{plan.stack}" if plan.stack else "",
        f"## Project Directory\n{plan.project_dir}" if plan.project_dir else "",
        f"## Discovery Results\n{discovery_summary}",
        f"## Remaining Planned Steps\n{remaining_summary}",
        f"\nConstraints: maximum {PolicySupervisor.max_subtasks} subtasks if replanning.",
    ]
    user_parts = [p for p in user_parts if p]

    model_id = _planner_model_id()
    response = await client.chat.completions.create(
        model=model_id,
        temperature=0.1,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ],
        response_format={"type": "json_object"},
    )

    if tracker and response.usage:
        tracker.record(
            response.usage, model=model_id,
            label="discovery_checkpoint",
        )

    raw = response.choices[0].message.content or "{}"
    data = _parse_plan_json(raw)

    action = data.get("action", "continue")
    if action == "continue":
        logger.info("Discovery checkpoint: plan is valid — continuing")
        return None

    reason = data.get("reason", "assumptions invalidated")
    logger.info("Discovery checkpoint: replan needed — %s", reason[:120])

    new_subtasks: list[SubTask] = []
    for st in data.get("subtasks", []):
        new_subtasks.append(SubTask(
            id=st.get("id", f"checkpoint_step_{len(new_subtasks) + 1}"),
            description=st.get("description", ""),
            worker=st.get("worker", "llm"),
            worker_args=st.get("worker_args", {}),
            done_criteria=st.get("done_criteria", ""),
            depends_on=st.get("depends_on", []),
        ))

    max_allowed = PolicySupervisor.max_subtasks
    if len(new_subtasks) > max_allowed:
        new_subtasks = new_subtasks[:max_allowed]

    if not new_subtasks:
        logger.warning("Discovery checkpoint returned replan with no subtasks")
        return None

    return new_subtasks


async def checkpoint_milestone(
    plan: ExecutionPlan,
    completed_results: list[dict[str, str]],
    remaining_steps: list[SubTask],
    passed_steps_total: int,
    tracker=None,
) -> list[SubTask] | None:
    """LLM sanity check after every N passed subtasks. Returns replacement subtasks or None."""
    from policy_loader import PolicySupervisor

    client = _build_planner_client()
    system_prompt = _load_milestone_checkpoint_prompt()

    completed_summary = "\n".join(
        f"- [{r['id']}] {r.get('description', '')}: {r.get('result', '(no output)')[:400]}"
        for r in completed_results
    ) or "(none)"

    remaining_summary = "\n".join(
        f"- [{st.id}] worker={st.worker} — {st.description}"
        for st in remaining_steps
    ) or "(no remaining steps)"

    user_parts = [
        f"## Original Goal\n{plan.goal}",
        f"## Definition of Done\n{plan.done}",
        f"## Stack\n{plan.stack}" if plan.stack else "",
        f"## Project Directory\n{plan.project_dir}" if plan.project_dir else "",
        f"## Passed subtasks so far (count)\n{passed_steps_total}",
        f"## Recently completed (summaries)\n{completed_summary}",
        f"## Remaining planned steps\n{remaining_summary}",
        f"\nConstraints: maximum {PolicySupervisor.max_subtasks} subtasks if replanning.",
    ]
    user_parts = [p for p in user_parts if p]

    model_id = _planner_model_id()
    response = await client.chat.completions.create(
        model=model_id,
        temperature=0.1,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ],
        response_format={"type": "json_object"},
    )

    if tracker and response.usage:
        tracker.record(
            response.usage, model=model_id,
            label="milestone_checkpoint",
        )

    raw = response.choices[0].message.content or "{}"
    data = _parse_plan_json(raw)

    action = data.get("action", "continue")
    if action == "continue":
        logger.info("Milestone checkpoint: continuing")
        return None

    reason = data.get("reason", "milestone adjustment")
    logger.info("Milestone checkpoint: replan — %s", reason[:120])

    new_subtasks: list[SubTask] = []
    for st in data.get("subtasks", []):
        new_subtasks.append(SubTask(
            id=st.get("id", f"milestone_step_{len(new_subtasks) + 1}"),
            description=st.get("description", ""),
            worker=st.get("worker", "llm"),
            worker_args=st.get("worker_args", {}),
            done_criteria=st.get("done_criteria", ""),
            depends_on=st.get("depends_on", []),
        ))

    max_allowed = PolicySupervisor.max_subtasks
    if len(new_subtasks) > max_allowed:
        new_subtasks = new_subtasks[:max_allowed]

    if not new_subtasks:
        logger.warning("Milestone checkpoint returned replan with no subtasks")
        return None

    return new_subtasks
