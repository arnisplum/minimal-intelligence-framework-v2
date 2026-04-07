"""
Structured intermediate objects that flow between the three core layers.

Pipeline:  Decision  →  Constraint  →  Execution

Every layer produces an inspectable, serialisable object.
No hidden branching — every step is a clear data contract.

Core formula:
    Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums — small closed vocabularies instead of magic strings
# ---------------------------------------------------------------------------

class DecisionMode(str, Enum):
    """What kind of action the AI believes is ideal."""
    DIRECT = "direct"       # answer from internal reasoning alone
    TOOL = "tool"           # external tool / capability needed
    MEMORY = "memory"       # answer lives in stored context
    CLARIFY = "clarify"     # request is ambiguous, ask user
    PLAN = "plan"           # multi-step decomposition needed
    EXECUTE = "execute"     # execute a previously approved plan
    AGENT = "agent"         # iterative reasoning with multiple tool calls


class ApprovalLevel(str, Enum):
    NONE = "none"
    SESSION_GRANT = "session_grant"  # first write asks, rest auto-approved in session
    INFORM = "inform"       # proceed but tell user what happened
    ASK = "ask"             # block until user approves


# ---------------------------------------------------------------------------
# Request  —  what arrives from the user / frontend
# ---------------------------------------------------------------------------

class TaskRequest(BaseModel):
    """Raw incoming request before any AI processing."""
    user_input: str
    session_id: str = ""
    project: str = "default"
    agent_mode: bool = False
    llm_provider: str | None = Field(
        default=None,
        description=(
            "Optional policy llm_providers id (e.g. 'qwen', 'qwen36'). "
            "Omit or empty for default PolicyLLM route."
        ),
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Optional extras, e.g. attachment_ids and attachments (from "
            "POST /projects/{name}/sessions/{id}/attachments) for chat uploads."
        ),
    )


# ---------------------------------------------------------------------------
# Formula inputs  (M, T, W, G)
# ---------------------------------------------------------------------------

class FormulaContext(BaseModel):
    """
    The four semantic inputs the Decision layer evaluates.

    M = memory   — relevant retrieved context
    T = task     — what the user wants done
    W = why      — why it matters / purpose
    G = goal     — definition of done
    """
    memory: str = Field(default="", description="M — static context from memory (profile, project, compressed history)")
    recent_turns: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Recent conversation turns for proper LLM user/assistant message formatting",
    )
    task: str = Field(description="T — what the user wants done")
    why: str = Field(default="", description="W — inferred purpose / motivation")
    goal: str = Field(default="", description="G — what 'done' looks like")
    agent_mode: bool = Field(default=False, description="Whether Agent Mode is currently enabled")
    session_id: str = Field(default="", description="Current session ID for session-scoped grants")
    project: str = Field(default="", description="Active chat project name (for scoped tool policy)")
    project_dir: str = Field(default="", description="Target project directory for supervisor tasks")
    trace_id: str = Field(default="", description="Unique request trace ID for debugging")
    token_tracker: Any = Field(default=None, exclude=True, description="Runtime TokenTracker instance (not serialised)")


# ---------------------------------------------------------------------------
# Decision output  —  what the AI brain produces
# ---------------------------------------------------------------------------

class DecisionResult(BaseModel):
    """
    Structured output of the Decision layer.
    The AI determines the *ideal* action before any constraints are applied.
    """
    mode: DecisionMode = Field(
        description="The kind of action the AI believes is needed"
    )
    needs_external_data: bool = Field(
        default=False,
        description="Whether the answer requires information the AI doesn't have",
    )
    intent_summary: str = Field(
        description="One-sentence semantic summary of what the user actually needs"
    )
    reason: str = Field(
        description="Plain-language explanation of why this mode was chosen"
    )
    preferred_capability: str | None = Field(
        default=None,
        description=(
            "Optional suggestion of a capability family (e.g. 'web.search'). "
            "NOT required even when mode is TOOL. AI should only suggest a "
            "capability when it is confident one is needed. null is a valid "
            "and expected value — it means the AI chose not to specify."
        ),
    )
    confidence: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="How confident the decision layer is (0–1)",
    )
    direct_answer: str | None = Field(
        default=None,
        description="If mode=DIRECT, the answer produced by the decision layer itself",
    )
    clarification_question: str | None = Field(
        default=None,
        description="If mode=CLARIFY, the question to ask the user",
    )
    tool_args: dict[str, Any] | None = Field(
        default=None,
        description=(
            "When mode=TOOL, the AI-extracted arguments for the tool call. "
            "Keys should match the tool's expected parameter names "
            "(e.g. {'query': '...'} for web.search, {'path': '...'} for filesystem.read). "
            "null means the AI did not extract arguments — executor will fall back "
            "to using the raw task text."
        ),
    )
    plan_id: str | None = Field(
        default=None,
        description=(
            "When mode=EXECUTE, the plan_id of the approved plan to execute. "
            "When mode=PLAN, null (the plan_id is assigned after generation). "
            "null for all other modes."
        ),
    )


# ---------------------------------------------------------------------------
# Constraint output  —  what the rules/permissions layer produces
# ---------------------------------------------------------------------------

class ConstraintResult(BaseModel):
    """
    Structured output of the Constraint layer.

    Constraint answers ONLY: is this allowed? what capabilities may be used?
    does the user need to approve?

    Constraint NEVER rewrites the decision mode.
    Constraint NEVER chooses a fallback execution path.
    If allowed=False, the Executor decides what actually happens
    (using policy fallbacks).
    """
    allowed: bool = Field(
        description="Whether the decision's requested mode is permitted"
    )
    allowed_capabilities: list[str] = Field(
        default_factory=list,
        description="Capability families the executor may use (empty = none cleared)",
    )
    approval_required: ApprovalLevel = Field(
        default=ApprovalLevel.NONE,
        description="Whether user approval is needed before execution",
    )
    reason: str = Field(
        description="Why constraints were applied (or 'no constraints needed')",
    )
    original_mode: DecisionMode = Field(
        description="The AI's original decision mode, preserved unmodified",
    )
    original_intent: str = Field(
        description="The AI's original intent summary, preserved unmodified",
    )
    unresolved: bool = Field(
        default=False,
        description=(
            "True when the decision cannot cleanly proceed "
            "(e.g. tool mode with no capability, or preferred capability unavailable) "
            "but constraint is not silently fixing it"
        ),
    )
    low_confidence_flag: bool = Field(
        default=False,
        description="True when the AI's decision confidence is below the system threshold",
    )
    feasibility: str | None = Field(
        default=None,
        description=(
            "When a preferred capability is unavailable, classifies it as "
            "'buildable', 'external_system', or 'unrealistic'. "
            "Signal only — never used to block or change the decision."
        ),
    )
    agent_mode_needed: bool = Field(
        default=False,
        description="True when the action requires Agent Mode to be enabled",
    )
    content_safety_flag: bool = Field(
        default=False,
        description="True when input triggers content safety heuristics",
    )
    content_safety_category: str = Field(
        default="",
        description="Harm category that triggered the flag (empty if clean)",
    )


# ---------------------------------------------------------------------------
# Execution result  —  what the Executor returns
# ---------------------------------------------------------------------------

class ExecutionResult(BaseModel):
    """
    Final output produced by the Execution layer.
    The executor does not guess — it receives already-shaped instructions.
    """
    success: bool
    output: str = Field(description="The answer or result to show the user")
    mode_used: DecisionMode = Field(description="Which mode actually executed")
    capability_used: str | None = Field(
        default=None,
        description="Which capability was invoked, if any",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Extra data for logging / mission control",
    )


# ---------------------------------------------------------------------------
# Verification result  —  output quality gate
# ---------------------------------------------------------------------------

class VerificationResult(BaseModel):
    """
    Output quality check — runs after executor, before response.

    Pure heuristic v1: no LLM needed. Checks for structural issues like
    empty output, tool mode with no tool, low confidence, constraint violations.

    Recommendation:
        accept   — output is good, send to user
        retry    — quality below threshold, re-run executor
        escalate — retry failed or score too low, ask user for clarification
    """
    passed: bool = Field(description="True if no issues were detected")
    quality_score: float = Field(
        ge=0.0, le=1.0,
        description="Composite quality score (1.0 = perfect, 0.0 = unusable)",
    )
    issues: list[str] = Field(
        default_factory=list,
        description="List of issue codes detected (empty = clean)",
    )
    recommendation: str = Field(
        description="'accept' | 'retry' | 'escalate'",
    )


# ---------------------------------------------------------------------------
# Supervisor — multi-step autonomous execution (Phase 5)
# ---------------------------------------------------------------------------

WorkerType = Literal["llm", "filesystem", "terminal", "browser", "web"]
SubTaskStatus = Literal["pending", "running", "passed", "failed", "skipped"]
PlanStatus = Literal["draft", "approved", "active", "completed", "failed", "cancelled"]


class SubTask(BaseModel):
    """Single step in a supervisor execution plan."""
    id: str = Field(description="Unique step ID, e.g. 'step_1'")
    description: str = Field(description="What this step does")
    worker: WorkerType = Field(description="Which worker executes this step")
    worker_args: dict[str, Any] = Field(
        default_factory=dict,
        description="Arguments passed to the worker",
    )
    done_criteria: str = Field(description="How to verify this step is complete")
    depends_on: list[str] = Field(
        default_factory=list,
        description="Step IDs that must complete before this one",
    )
    status: SubTaskStatus = "pending"
    result: str = Field(default="", description="Output captured from execution")
    error: str = Field(default="", description="Error message if failed")
    retries: int = Field(default=0, description="How many times this step was retried")


class ExecutionPlan(BaseModel):
    """Structured plan for autonomous multi-step execution."""
    plan_id: str = Field(description="Unique plan identifier")
    goal: str = Field(description="The original user request")
    why: str = Field(default="", description="W — purpose / motivation")
    done: str = Field(description="D — overall definition of done")
    subtasks: list[SubTask] = Field(default_factory=list)
    status: PlanStatus = "draft"
    current_step_index: int = Field(default=0, description="Next subtask to execute")
    total_iterations: int = Field(default=0, description="Total loop iterations so far")
    project_dir: str = Field(
        default="",
        description="Filesystem path where project.md lives and files are created",
    )
    stack: str = Field(
        default="",
        description="Tech stack summary (e.g. 'Python, FastAPI, SQLite')",
    )
    created_at: str = Field(default="")
    updated_at: str = Field(default="")


class SupervisorTrace(BaseModel):
    """Record of one supervisor plan execution for debugging / mission control."""
    plan: ExecutionPlan
    step_logs: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Per-step execution log entries",
    )
    timing_ms: dict[str, float] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Full pipeline trace  —  the entire inspectable chain
# ---------------------------------------------------------------------------

class PipelineTrace(BaseModel):
    """
    Complete record of one request flowing through the three layers.
    Every field is inspectable for debugging and mission control.
    """
    request: TaskRequest
    context: FormulaContext
    decision: DecisionResult
    constraint: ConstraintResult
    execution: ExecutionResult
    verification: VerificationResult | None = Field(
        default=None,
        description="Output quality check result (None if verification is disabled)",
    )
    timing_ms: dict[str, float] = Field(
        default_factory=dict,
        description=(
            "Per-stage wall-clock timing in milliseconds. "
            "Keys: retrieval, decision, constraint, execution, total"
        ),
    )
    token_usage: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Cumulative LLM token consumption for this request. "
            "Keys: prompt_tokens, completion_tokens, total_tokens, call_count, "
            "estimated_cost_usd, per_call"
        ),
    )
