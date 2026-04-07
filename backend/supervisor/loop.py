"""
Supervisor Loop — iterate through subtasks: execute → verify → next.

Supports parallel execution of independent subtasks (Phase 6E):
    1. Build a "ready batch" — all pending subtasks whose dependencies are met
    2. If batch has 1 task → run inline (zero overhead)
    3. If batch has 2+ tasks → run concurrently via asyncio.gather()
    4. After batch completes → check for failures, update docs, repeat

Sequential fallback: set supervisor.parallel_subtasks = false in policy.json.

The loop respects policy bounds:
    - max_retries_per_subtask
    - max_total_iterations
    - require_approval_before_execute
    - parallel_subtasks (Phase 6E)
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

from schemas import ExecutionPlan, SubTask, SupervisorTrace
from supervisor.workers import execute_subtask
from supervisor.subtask_validate import validate_subtask_args
from supervisor.store import save_plan, append_log
from supervisor.project_doc import ensure_project_md, update_step_in_md, write_final_summary
from supervisor.events import clear_event_buffer, emit_step, emit_plan_status
from supervisor.planner import (
    replan,
    replan_recovery,
    checkpoint_discovery,
    checkpoint_milestone,
)
from supervisor.failure_recovery import classify_recoverable_failure

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Discovery step classification
# ---------------------------------------------------------------------------

_MUTATING_VERBS = frozenset({
    "write", "create", "install", "build", "mkdir", "npm", "pip", "init",
    "rm", "mv", "cp", "touch", "chmod", "git", "make", "cargo", "npx",
})


def _is_discovery_step(subtask: SubTask) -> bool:
    """A step is 'discovery' if it only reads/inspects the environment."""
    if subtask.worker == "web":
        return True
    if subtask.worker == "filesystem":
        return subtask.worker_args.get("action", "") in ("read", "list")
    if subtask.worker == "terminal":
        cmd = subtask.worker_args.get("command", "").lower()
        tokens = cmd.split()
        if not tokens:
            return False
        first = tokens[0].split("/")[-1]
        return first not in _MUTATING_VERBS and not any(v in cmd for v in _MUTATING_VERBS)
    return False


def _peek_next_pending(plan: ExecutionPlan) -> SubTask | None:
    """Return the first pending subtask, or None if none remain."""
    for st in plan.subtasks:
        if st.status == "pending":
            return st
    return None


async def run_plan(plan: ExecutionPlan) -> SupervisorTrace:
    """
    Execute an approved plan step by step (or in parallel batches).

    Returns a SupervisorTrace with the final plan state and step logs.
    """
    from policy_loader import PolicyRules, PolicySupervisor

    effective_max = PolicySupervisor.max_total_iterations
    if not PolicyRules.allow_uncontrolled_loops:
        hard_cap = 100
        if effective_max > hard_cap:
            logger.warning(
                "allow_uncontrolled_loops=false — capping max_total_iterations from %d to %d",
                effective_max, hard_cap,
            )
            effective_max = hard_cap

    parallel_enabled = PolicySupervisor.parallel_subtasks

    t_start = time.perf_counter()
    timing: dict[str, float] = {}
    step_logs: list[dict[str, Any]] = []

    plan.status = "active"
    save_plan(plan)

    clear_event_buffer(plan.plan_id)

    ensure_project_md(plan)
    emit_plan_status(plan.plan_id, "active", f"Starting execution: {plan.goal[:80]}")

    logger.info("Supervisor start — plan=%s goal=%s parallel=%s", plan.plan_id, plan.goal[:80], parallel_enabled)

    failure_replans_done = 0
    checkpoint_replans_done = 0
    passed_steps_total = 0
    discovery_findings: list[dict[str, str]] = []
    discovery_checkpoint_done = False

    while True:
        batch = _next_ready_batch(plan)
        if not batch:
            break

        if plan.total_iterations >= effective_max:
            logger.warning(
                "Max total iterations (%d) reached — stopping plan %s",
                effective_max, plan.plan_id,
            )
            plan.status = "failed"
            for st in batch:
                _log_step(step_logs, plan.plan_id, st, "iteration_limit",
                          error="Max total iterations reached")
            break

        if not parallel_enabled or len(batch) == 1:
            for subtask in batch:
                plan.current_step_index = _subtask_index(subtask, plan)
                plan.total_iterations += 1

                if plan.total_iterations > effective_max:
                    plan.status = "failed"
                    _log_step(step_logs, plan.plan_id, subtask, "iteration_limit",
                              error="Max total iterations reached")
                    break

                _inject_dependency_results(subtask, plan)

                if not _preflight_validate_subtask(subtask, plan, step_logs):
                    success = False
                else:
                    success = await _execute_with_retries(
                        subtask, plan, step_logs,
                        max_retries=PolicySupervisor.max_retries_per_subtask,
                        effective_max_iter=effective_max,
                    )

                _update_md_safe(plan, subtask)

                if not success:
                    replanned = await _try_replan(
                        plan, subtask, step_logs, failure_replans_done, PolicySupervisor,
                    )
                    if replanned:
                        failure_replans_done += 1
                    else:
                        plan.status = "failed"
                    break

                passed_steps_total += 1
                milestone_hit, checkpoint_replans_done = await _try_milestone_checkpoint(
                    plan, step_logs, passed_steps_total, checkpoint_replans_done,
                    PolicySupervisor,
                )
                if milestone_hit:
                    break

                if success and _is_discovery_step(subtask):
                    discovery_findings.append({
                        "id": subtask.id,
                        "description": subtask.description,
                        "result": subtask.result or "",
                    })

                if (success
                        and discovery_findings
                        and not discovery_checkpoint_done):
                    nxt = _peek_next_pending(plan)
                    if nxt is None or not _is_discovery_step(nxt):
                        discovery_checkpoint_done = True
                        replanned, checkpoint_replans_done = await _try_discovery_checkpoint(
                            plan, discovery_findings, step_logs,
                            checkpoint_replans_done, PolicySupervisor,
                        )
                        if replanned:
                            break

            if plan.status == "failed":
                break
        else:
            logger.info(
                "Parallel batch: %d subtasks — %s",
                len(batch), [s.id for s in batch],
            )
            for st in batch:
                plan.total_iterations += 1
                _inject_dependency_results(st, plan)

            pre_ok = [_preflight_validate_subtask(st, plan, step_logs) for st in batch]

            async def _run_if_valid(st: SubTask, ok: bool) -> bool:
                if not ok:
                    return False
                return await _execute_with_retries(
                    st, plan, step_logs,
                    max_retries=PolicySupervisor.max_retries_per_subtask,
                    effective_max_iter=effective_max,
                )

            results = await asyncio.gather(*[
                _run_if_valid(st, ok) for st, ok in zip(batch, pre_ok)
            ])

            for st in batch:
                _update_md_safe(plan, st)

            if not all(results):
                failed_subtask = next(
                    (st for st, ok in zip(batch, results) if not ok), batch[0]
                )
                replanned = await _try_replan(
                    plan, failed_subtask, step_logs, failure_replans_done, PolicySupervisor,
                )
                if replanned:
                    failure_replans_done += 1
                else:
                    plan.status = "failed"
                    break
            else:
                milestone_break = False
                for st, ok in zip(batch, results):
                    if ok:
                        passed_steps_total += 1
                        mh, checkpoint_replans_done = await _try_milestone_checkpoint(
                            plan, step_logs, passed_steps_total,
                            checkpoint_replans_done, PolicySupervisor,
                        )
                        if mh:
                            milestone_break = True
                            break
                if milestone_break:
                    continue

                for st, ok in zip(batch, results):
                    if ok and _is_discovery_step(st):
                        discovery_findings.append({
                            "id": st.id,
                            "description": st.description,
                            "result": st.result or "",
                        })

                if discovery_findings and not discovery_checkpoint_done:
                    nxt = _peek_next_pending(plan)
                    if nxt is None or not _is_discovery_step(nxt):
                        discovery_checkpoint_done = True
                        _disc_rep, checkpoint_replans_done = await _try_discovery_checkpoint(
                            plan, discovery_findings, step_logs,
                            checkpoint_replans_done, PolicySupervisor,
                        )

    # Handle remaining unreachable subtasks
    pending = [st for st in plan.subtasks if st.status == "pending"]
    if pending and plan.status == "failed":
        for st in pending:
            st.status = "skipped"
            _log_step(step_logs, plan.plan_id, st, "skipped",
                      error="Skipped — prior dependency failed")

    if plan.status == "active":
        all_passed = all(st.status == "passed" for st in plan.subtasks)
        plan.status = "completed" if all_passed else "failed"

    plan.updated_at = datetime.now(timezone.utc).isoformat()
    save_plan(plan)

    if plan.project_dir:
        try:
            write_final_summary(plan.project_dir, plan)
        except Exception:
            logger.exception("Failed to write final summary to project.md")

    emit_plan_status(plan.plan_id, plan.status, f"Plan finished: {plan.status}")

    timing["total"] = round((time.perf_counter() - t_start) * 1000, 1)

    logger.info(
        "Supervisor done — plan=%s status=%s iterations=%d timing=%s",
        plan.plan_id, plan.status, plan.total_iterations, timing,
    )

    return SupervisorTrace(
        plan=plan,
        step_logs=step_logs,
        timing_ms=timing,
    )


# ---------------------------------------------------------------------------
# Adaptive re-planning (Phase 8E)
# ---------------------------------------------------------------------------

async def _try_replan(
    plan: ExecutionPlan,
    failed_subtask: SubTask,
    step_logs: list[dict[str, Any]],
    failure_replans_done: int,
    policy,
) -> bool:
    """Attempt to re-plan remaining subtasks after a failure.

    Uses recovery replan (fix + re-verify) when the failure is classified recoverable;
    otherwise full replan. Returns True if replanning succeeded.
    """
    from policy_loader import PolicySupervisor

    if not policy.replan_on_failure:
        return False

    max_fail = getattr(
        policy, "max_replans_on_failure", PolicySupervisor.max_replans_on_failure,
    )
    if failure_replans_done >= max_fail:
        logger.info(
            "Failure replan budget exhausted (%d/%d) — marking plan failed",
            failure_replans_done, max_fail,
        )
        return False

    completed_results = [
        {"id": st.id, "description": st.description, "result": st.result or ""}
        for st in plan.subtasks if st.status == "passed"
    ]
    error_reason = failed_subtask.error or "Unknown error"

    info = classify_recoverable_failure(failed_subtask)
    new_subtasks: list[SubTask] = []
    used_recovery = False

    try:
        if info.recoverable:
            new_subtasks = await replan_recovery(
                plan=plan,
                failed_step=failed_subtask,
                completed_results=completed_results,
                error_reason=error_reason,
                inferred_paths=info.inferred_paths,
                verify_command=info.verify_command,
            )
            if new_subtasks:
                used_recovery = True
        if not new_subtasks:
            if info.recoverable:
                logger.info(
                    "Recovery replan empty — falling back to full replan for %s",
                    failed_subtask.id,
                )
            new_subtasks = await replan(
                plan=plan,
                failed_step=failed_subtask,
                completed_results=completed_results,
                error_reason=error_reason,
            )
    except Exception:
        logger.exception("Replan LLM call failed for plan %s", plan.plan_id)
        return False

    if not new_subtasks:
        logger.info("Replan returned no subtasks — goal deemed unachievable")
        _log_step(step_logs, plan.plan_id, failed_subtask, "replan_empty",
                  error="Replanner determined goal is unachievable after failure")
        return False

    plan.subtasks = [st for st in plan.subtasks if st.status != "pending"] + new_subtasks

    outcome = "recovery_replan" if used_recovery else "replanned"
    _log_step(
        step_logs, plan.plan_id, failed_subtask, outcome,
        error=(
            f"{'Recovery r' if outcome == 'recovery_replan' else 'R'}eplan: "
            f"{len(new_subtasks)} new steps (failure replan #{failure_replans_done + 1})"
        ),
    )

    save_plan(plan)
    emit_plan_status(
        plan.plan_id, "active",
        f"Replanned after failure of {failed_subtask.id} — {len(new_subtasks)} new steps",
    )

    logger.info(
        "Failure replan %d/%d (%s) for plan %s — %d new subtasks after %s",
        failure_replans_done + 1, max_fail, outcome, plan.plan_id,
        len(new_subtasks), failed_subtask.id,
    )
    return True


# ---------------------------------------------------------------------------
# Discovery checkpoint (post-discovery replan)
# ---------------------------------------------------------------------------

async def _try_discovery_checkpoint(
    plan: ExecutionPlan,
    discovery_findings: list[dict[str, str]],
    step_logs: list[dict[str, Any]],
    checkpoint_replans_done: int,
    policy,
) -> tuple[bool, int]:
    """Evaluate the plan after discovery steps finish.

    Returns (replaced_pending, updated_checkpoint_replans_done).
    """
    from policy_loader import PolicySupervisor

    if not getattr(policy, "discovery_checkpoint", True):
        return False, checkpoint_replans_done

    max_ck = getattr(
        policy, "max_replans_checkpoint", PolicySupervisor.max_replans_checkpoint,
    )
    if checkpoint_replans_done >= max_ck:
        logger.info(
            "Checkpoint replan budget exhausted (%d/%d) — skipping discovery checkpoint",
            checkpoint_replans_done, max_ck,
        )
        return False, checkpoint_replans_done

    remaining = [st for st in plan.subtasks if st.status == "pending"]
    if not remaining:
        return False, checkpoint_replans_done

    try:
        new_subtasks = await checkpoint_discovery(
            plan=plan,
            discovery_results=discovery_findings,
            remaining_steps=remaining,
        )
    except Exception:
        logger.exception("Discovery checkpoint LLM call failed for plan %s", plan.plan_id)
        return False, checkpoint_replans_done

    if new_subtasks is None:
        return False, checkpoint_replans_done

    plan.subtasks = [st for st in plan.subtasks if st.status != "pending"] + new_subtasks

    last_discovery = next(
        (st for st in reversed(plan.subtasks) if st.status == "passed"),
        plan.subtasks[0],
    )
    next_ck = checkpoint_replans_done + 1
    _log_step(
        step_logs, plan.plan_id, last_discovery, "discovery_checkpoint",
        error=(
            f"Discovery checkpoint: {len(new_subtasks)} new steps replace {len(remaining)} "
            f"pending (checkpoint replan #{next_ck})"
        ),
    )

    save_plan(plan)
    emit_plan_status(
        plan.plan_id, "active",
        f"Discovery checkpoint adjusted plan — {len(new_subtasks)} new steps",
    )

    logger.info(
        "Discovery checkpoint %d/%d for plan %s — replaced %d pending with %d new subtasks",
        next_ck, max_ck, plan.plan_id,
        len(remaining), len(new_subtasks),
    )
    return True, next_ck


async def _try_milestone_checkpoint(
    plan: ExecutionPlan,
    step_logs: list[dict[str, Any]],
    passed_steps_total: int,
    checkpoint_replans_done: int,
    policy,
) -> tuple[bool, int]:
    """Periodic LLM sanity check. Returns (did_replan, updated_checkpoint_replans_done)."""
    from policy_loader import PolicySupervisor

    enabled = getattr(
        policy, "milestone_checkpoint_enabled", PolicySupervisor.milestone_checkpoint_enabled,
    )
    n = getattr(
        policy, "milestone_every_n_passed_steps", PolicySupervisor.milestone_every_n_passed_steps,
    )
    if not enabled or n <= 0 or passed_steps_total % n != 0:
        return False, checkpoint_replans_done

    max_ck = getattr(
        policy, "max_replans_checkpoint", PolicySupervisor.max_replans_checkpoint,
    )
    if checkpoint_replans_done >= max_ck:
        logger.info(
            "Milestone checkpoint skipped — budget exhausted (%d/%d)",
            checkpoint_replans_done, max_ck,
        )
        return False, checkpoint_replans_done

    remaining = [st for st in plan.subtasks if st.status == "pending"]
    if not remaining:
        return False, checkpoint_replans_done

    completed_results = [
        {"id": st.id, "description": st.description, "result": st.result or ""}
        for st in plan.subtasks
        if st.status == "passed"
    ]

    try:
        new_subtasks = await checkpoint_milestone(
            plan=plan,
            completed_results=completed_results,
            remaining_steps=remaining,
            passed_steps_total=passed_steps_total,
        )
    except Exception:
        logger.exception("Milestone checkpoint LLM call failed for plan %s", plan.plan_id)
        return False, checkpoint_replans_done

    if new_subtasks is None:
        return False, checkpoint_replans_done

    plan.subtasks = [st for st in plan.subtasks if st.status != "pending"] + new_subtasks

    anchor = next(
        (st for st in reversed(plan.subtasks) if st.status == "passed"),
        plan.subtasks[0],
    )
    next_ck = checkpoint_replans_done + 1
    _log_step(
        step_logs, plan.plan_id, anchor, "milestone_checkpoint",
        error=(
            f"Milestone checkpoint: {len(new_subtasks)} new steps replace {len(remaining)} "
            f"pending (checkpoint #{next_ck})"
        ),
    )

    save_plan(plan)
    emit_plan_status(
        plan.plan_id, "active",
        f"Milestone checkpoint — {len(new_subtasks)} new steps",
    )

    logger.info(
        "Milestone checkpoint %d/%d for plan %s — %d new subtasks",
        next_ck, max_ck, plan.plan_id, len(new_subtasks),
    )
    return True, next_ck


# ---------------------------------------------------------------------------
# Batch scheduling
# ---------------------------------------------------------------------------

def _next_ready_batch(plan: ExecutionPlan) -> list[SubTask]:
    """Find all pending subtasks whose dependencies are fully met.

    Returns an empty list when no more work can be done (all complete,
    all failed, or deadlock from unmet dependencies).
    """
    return [
        st for st in plan.subtasks
        if st.status == "pending" and _dependencies_met(st, plan)
    ]


def _subtask_index(subtask: SubTask, plan: ExecutionPlan) -> int:
    for i, st in enumerate(plan.subtasks):
        if st.id == subtask.id:
            return i
    return 0


# ---------------------------------------------------------------------------
# Pre-flight validation (after dependency injection)
# ---------------------------------------------------------------------------

def _preflight_validate_subtask(
    subtask: SubTask,
    plan: ExecutionPlan,
    step_logs: list[dict[str, Any]],
) -> bool:
    """If worker_args are invalid, mark failed and log. Returns False to skip execution."""
    verr = validate_subtask_args(subtask)
    if verr is None:
        return True

    subtask.status = "failed"
    subtask.error = verr
    subtask.retries = 0
    _log_step(
        step_logs, plan.plan_id, subtask, "validation_failed",
        error=verr,
        extra={"validation_error": verr},
    )
    emit_step(
        plan.plan_id, subtask.id, "failed",
        description=subtask.description, error=verr,
    )
    save_plan(plan)
    return False


# ---------------------------------------------------------------------------
# Execution with retries
# ---------------------------------------------------------------------------

async def _execute_with_retries(
    subtask: SubTask,
    plan: ExecutionPlan,
    step_logs: list[dict[str, Any]],
    max_retries: int,
    effective_max_iter: int = 1000,
) -> bool:
    """Execute a subtask with retry-on-failure. Returns True if passed."""
    plan_context = _build_plan_context(plan, subtask)

    for attempt in range(max_retries + 1):
        if attempt > 0:
            plan.total_iterations += 1
            if plan.total_iterations >= effective_max_iter:
                logger.warning("Max iterations reached during retry of %s", subtask.id)
                break

        subtask.status = "running"
        save_plan(plan)
        emit_step(plan.plan_id, subtask.id, "running", description=subtask.description)

        t0 = time.perf_counter()
        try:
            result = await execute_subtask(subtask, plan_context)
            elapsed = round((time.perf_counter() - t0) * 1000, 1)

            subtask.result = result
            subtask.status = "passed"
            subtask.retries = attempt

            _log_step(step_logs, plan.plan_id, subtask, "passed", elapsed_ms=elapsed)
            emit_step(plan.plan_id, subtask.id, "passed",
                      description=subtask.description, result=result, elapsed_ms=elapsed)
            save_plan(plan)
            return True

        except Exception as exc:
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            error_msg = str(exc)
            subtask.error = error_msg
            subtask.retries = attempt

            logger.warning(
                "Subtask %s attempt %d failed: %s",
                subtask.id, attempt + 1, error_msg[:200],
            )
            _log_step(step_logs, plan.plan_id, subtask, "failed",
                      error=error_msg, elapsed_ms=elapsed)
            emit_step(plan.plan_id, subtask.id, "failed",
                      description=subtask.description, error=error_msg, elapsed_ms=elapsed)

            if attempt < max_retries:
                plan_context = _build_retry_context(plan, subtask, error_msg)

    subtask.status = "failed"
    save_plan(plan)
    return False


# ---------------------------------------------------------------------------
# Dependency helpers
# ---------------------------------------------------------------------------

def _update_md_safe(plan: ExecutionPlan, subtask: SubTask) -> None:
    """Update project.md without crashing the loop on error."""
    if not plan.project_dir:
        return
    try:
        update_step_in_md(plan.project_dir, subtask, subtask.status)
    except Exception:
        logger.exception("Failed to update project.md for step %s", subtask.id)


def _inject_dependency_results(subtask: SubTask, plan: ExecutionPlan) -> None:
    """Inject dependency step results into worker_args.

    When a filesystem write step has empty 'content' but depends on an LLM step,
    the LLM's output is the content to write. Same for any worker_args that
    reference previous step results via {step_X.result} placeholders.
    """
    if not subtask.depends_on:
        return

    result_map = {st.id: st.result for st in plan.subtasks if st.status == "passed"}

    for key, val in list(subtask.worker_args.items()):
        if isinstance(val, str):
            for step_id, result in result_map.items():
                placeholder = f"{{{step_id}.result}}"
                if placeholder in val:
                    subtask.worker_args[key] = val.replace(placeholder, result)

    if subtask.worker == "filesystem":
        action = subtask.worker_args.get("action", "")
        content = subtask.worker_args.get("content", "")
        if action == "write" and not content:
            for dep_id in subtask.depends_on:
                dep_result = result_map.get(dep_id, "")
                if dep_result:
                    subtask.worker_args["content"] = dep_result
                    logger.info(
                        "Injected %s result (%d chars) as content for %s",
                        dep_id, len(dep_result), subtask.id,
                    )
                    break


def _dependencies_met(subtask: SubTask, plan: ExecutionPlan) -> bool:
    """Check if all declared dependencies have passed."""
    if not subtask.depends_on:
        return True
    status_map = {st.id: st.status for st in plan.subtasks}
    return all(status_map.get(dep) == "passed" for dep in subtask.depends_on)


def _build_plan_context(plan: ExecutionPlan, current: SubTask) -> str:
    """Build context string showing plan state for the current worker."""
    parts = [f"Goal: {plan.goal}"]
    if plan.done:
        parts.append(f"Done criteria: {plan.done}")

    completed = [
        st for st in plan.subtasks
        if st.status == "passed" and st.id != current.id
    ]
    if completed:
        parts.append("\nCompleted steps:")
        for st in completed[-5:]:
            result_preview = st.result[:200] if st.result else "(no output)"
            parts.append(f"  - {st.id}: {st.description} → {result_preview}")

    parts.append(f"\nCurrent step: {current.id} — {current.description}")
    return "\n".join(parts)


def _build_retry_context(plan: ExecutionPlan, subtask: SubTask, error: str) -> str:
    """Build context for a retry attempt, including failure information."""
    base = _build_plan_context(plan, subtask)
    return (
        f"{base}\n\n"
        f"RETRY: Previous attempt failed.\n"
        f"Error: {error[:500]}\n"
        f"Adjust your approach and try again."
    )


def _log_step(
    step_logs: list[dict[str, Any]],
    plan_id: str,
    subtask: SubTask,
    outcome: str,
    *,
    error: str = "",
    elapsed_ms: float = 0,
    extra: dict[str, Any] | None = None,
) -> None:
    """Record a step execution in both the in-memory log and disk log."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "step_id": subtask.id,
        "description": subtask.description,
        "worker": subtask.worker,
        "outcome": outcome,
        "retries": subtask.retries,
        "elapsed_ms": elapsed_ms,
    }
    if error:
        entry["error"] = error[:1000]
    if subtask.result:
        entry["result_preview"] = subtask.result[:300]
    if extra:
        entry.update(extra)

    step_logs.append(entry)
    append_log(plan_id, entry)
