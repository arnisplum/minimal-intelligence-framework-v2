# NVIDIA Tool Integration Plan for AP

> Research completed April 2026. Based on AP architecture analysis + NVIDIA ecosystem evaluation.
> This document is the single source of truth for what, why, and how to integrate NVIDIA tools into AP.

---

## Current AP Architecture (Do Not Break)

```
User → API → Brain Pipeline
               ├── Retrieve Memory (retriever.py)
               ├── Decision (decision.py → GPT-5.4 via OpenAI API)
               ├── Constraint (constraint.py → pure Python, no LLM)
               ├── Executor (executor.py → GPT-5.4 via OpenAI API)
               └── Background: Memory Engine (pipeline.py)
                    ├── Observe → Classify → Route (GPT-5.4-mini)
                    ├── Compress (GPT-5.4-mini)
                    └── Promote (GPT-5.4-mini)

Config: policy.json → all governance, models, temperatures, URLs
LLM:    llm_client.py (decision/executor) + memory/llm.py (memory ops)
Both:   AsyncOpenAI client, already supports custom base_url
```

Loop: **Plan → Instruct → Execute → Verify → Decide → Update → Repeat**

Core formula: `Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )`

---

## Summary Table

| Tool | Use Case for AP | Fit | Adopt? |
|------|-----------------|-----|--------|
| Nemotron 3 Nano 4B | Local memory ops (classify, compress) | **High** | Yes — Phase 1 |
| NIM (Inference Microservices) | Serve Nemotron locally via OpenAI-compatible API | **Low for 8GB GPU** | No — OOM'd. Using Ollama instead. NIM needs 16GB+ VRAM |
| NeMo Evaluation Framework | Verification layer (output quality scoring) | **High** | Concepts only — Phase 2 |
| NeMo YAML Config Patterns | Policy profiles (local/cloud/offline) | **Medium** | Config inheritance concept — Phase 3 |
| AI-Q Research Routing | Shallow/deep research paths | **Medium** | Pattern only — Phase 4 |
| Blueprint Patterns | Structured handoffs, success criteria, escalation | **Medium** | Design patterns only |
| Nemotron 3 Nano 30B | Local decision/planning (needs GPU upgrade) | **Medium** | Not now — future hardware |
| Nemotron 3 Super 120B | Frontier reasoning | **Low** | No — GPT-5.4 already covers this |
| Nemotron VoiceChat | Voice interface | **None** | No — AP has no voice UI |
| Nemotron Content Safety | Content moderation | **None** | No — policy.json handles safety |
| NeMo Agent Toolkit (full) | Agent framework | **None** | No — would replace AP architecture |
| NVIDIA AI Workbench | Model experimentation GUI | **None** | No — irrelevant to AP |

---

## What and Why

### 1. Nemotron 3 Nano 4B — Local Memory Model

**What:** NVIDIA's 3.97B parameter model with hybrid Mamba-Transformer architecture. Available as GGUF Q4_K_M (2.84 GB on disk, ~5 GB VRAM). Supports 262K context window.

**Why:**
- AP's memory pipeline (classify, compress, promote) runs in the background on every conversation turn via `memory/llm.py`
- Currently uses GPT-5.4-mini via OpenAI API — every background memory call costs money and depends on internet
- Nemotron Nano 4B handles structured JSON tasks (classification) and summarization (compression) well
- Mamba architecture = flat memory usage as context grows (no KV cache explosion). Critical for compressor which processes long chat histories
- Runs on RTX 4060 (8 GB VRAM) with 3 GB headroom
- Zero API cost for all background memory work. No rate limits. No internet dependency

**Why this model specifically:**
- 4B is the largest Nemotron that fits RTX 4060
- Nemotron 30B needs ~40 GB VRAM — doesn't fit
- Nemotron Super 120B needs 8× H100 — absurd for local
- Nano 4B scores well on instruction following (IFBench, IFEval) and tool-use benchmarks
- Low hallucination rate — important for memory classification accuracy

**What it replaces:** `memory_model: gpt-5.4-mini` in policy.json (for background ops only)

**What it does NOT replace:** Decision model (GPT-5.4) and executor text generation. Those need frontier-level reasoning and user-facing output quality that a 4B model cannot match.

---

### 2. NIM (NVIDIA Inference Microservices) — Local Model Server

**What:** Docker containers that serve models via REST API. Exposes `/v1/chat/completions`, `/v1/models` — same format as OpenAI API. Free for development on up to 16 GPUs.

**Why:**
- AP's `memory/llm.py` already creates an `AsyncOpenAI` client with configurable `base_url`
- `policy.json` already has `memory_base_url` field (currently null = OpenAI default)
- NIM is a literal drop-in: set `memory_base_url` to `http://localhost:8001/v1` and AP's memory pipeline uses local Nemotron with **zero code changes**
- NIM handles model loading, quantization, batching, health checks — things you'd have to build manually with raw llama.cpp or vLLM
- OpenAI SDK compatibility means no custom client code, no adapter layer, no new dependencies

**Why not just Ollama:**
- AP already tried Ollama (visible in policy.json comments: "Switched back from Ollama after llama3 8B failed compression quality tests")
- NIM has NVIDIA-optimized inference kernels for Nemotron specifically
- NIM supports structured output / JSON mode natively (required by `llm_json()` in memory/llm.py)
- Production-grade: health endpoints, metrics, proper error responses

**What it replaces:** Nothing. It's infrastructure — a way to serve Nemotron Nano 4B locally.

---

### 3. NeMo Evaluation Concepts — Verification Layer

**What:** NeMo Agent Toolkit includes an evaluation framework: register evaluators with decorators, run workflows against test datasets, score with metrics (accuracy, faithfulness, relevance). Plugin-based architecture.

**Why:**
- AP's supervisor loop currently has no verification step. The pipeline goes Decision → Constraint → Execute → done. There is no "did the output actually satisfy the intent?"
- The loop should be: Plan → Instruct → Execute → **Verify** → Decide → Repeat
- NeMo's evaluator pattern (Pydantic configs, decorator registration, pluggable metrics) maps cleanly to AP's existing patterns (Pydantic schemas everywhere, policy.json for config)
- Verification catches: empty/trivial outputs, tool-mode with no tool result, low confidence decisions, output-intent mismatch

**Why not adopt full NeMo Agent Toolkit:**
- NeMo is a complete agent framework (ReAct, ReWOO, router agents, LLM abstractions, workflow engine)
- Adopting it would replace AP's decision→constraint→execute pipeline — violating the core architecture
- AP only needs the evaluation concepts, not the framework

**What to adopt specifically:**
- Evaluator plugin pattern (register scoring functions)
- Dataset-driven evaluation (run AP against curated test cases)
- Quality metrics: output completeness, intent alignment, confidence correlation
- All implemented in pure Python within AP — no NeMo pip dependency

---

### 4. Policy Profiles — Configuration Inheritance

**What:** NeMo's YAML config supports `base: base-config.yml` to inherit and override settings. AP can adopt this for policy.json to support different environments.

**Why:**
- AP currently has one `policy.json` for everything
- Switching between local NIM and cloud OpenAI requires editing policy.json manually
- With profiles: `policy.json` (base) + `policy.local.json` (NIM override) + `policy.offline.json` (all local, degraded)
- Controlled by environment variable or CLI flag — no manual editing

**Why this matters for NVIDIA integration:**
- Phase 1 adds a local NIM backend. You need clean switching between local and cloud
- Future phases may add more local models. Profiles keep config manageable
- Matches how NeMo handles config variants without duplicating entire files

---

### 5. AI-Q Research Routing — Shallow/Deep Research Paths

**What:** AI-Q Blueprint uses a two-tier research system: intent classifier routes to either shallow research (bounded tool calls, fast) or deep research (multi-phase, planner → researcher → verifier → report).

**Why:**
- AP's TOOL mode currently does one tool call and synthesizes. No escalation for complex research queries
- Some user queries need a web search + quick answer (shallow). Others need multiple searches, cross-referencing, and structured reports (deep)
- AI-Q's pattern: shallow gets max 10 LLM turns / 5 tool calls. Deep gets a structured plan, isolated researcher context (prevents "lost in the middle"), and citation verification
- AP's decision layer already classifies intent — extending it with `research_depth` is a natural addition

**Why not adopt full AI-Q:**
- AI-Q depends on Dask (distributed execution), PostgreSQL (state persistence), LangGraph (state machine). All are heavy dependencies AP doesn't need
- AI-Q is enterprise-scale. AP is single-user
- Adopt the routing pattern and isolated context concept. Skip the infrastructure

---

### 6. Blueprint Design Patterns — Architecture Concepts

**What:** NVIDIA Blueprints implement patterns for multi-agent systems: structured JSON handoffs, explicit success criteria, confidence-based escalation, hard stop conditions.

**Why these patterns matter for AP:**

**Success criteria on ExecutionResult:**
- Currently `ExecutionResult` has `success: bool` and `output: str` but no measure of output quality
- Adding `quality_score` and `success_criteria_met` enables the verification layer to make decisions
- Blueprint pattern: agents self-evaluate whether they completed the task

**Confidence-based escalation:**
- AP's constraint layer flags `low_confidence` at threshold 0.4
- Blueprints go further: if confidence drops → escalate to human (clarify mode)
- AP can add this to the executor: if verification quality_score < threshold → retry or ask user

**Hard stop conditions:**
- AP has `max_tool_retries: 3` and `max_plan_steps: 10`
- Blueprints add: max total tokens spent, max wall-clock time per request, max loop iterations
- Worth adding to policy.json as safety bounds

---

## Implementation Steps

### Phase 1: Local Nemotron Nano 4B for Memory — COMPLETED

> **Status:** Done (April 3 2026)
> **Runtime:** Ollama (not NIM — see findings below)
> **Model:** `nemotron-3-nano:4b` (Q4_K_M, 2.8 GB on disk, ~5 GB VRAM)

**Goal:** Run all background memory operations (classify, compress, promote) locally. Zero API cost. No internet dependency for memory.

#### What happened with NIM

NIM was the original plan but both available profiles OOM'd on RTX 4060 Laptop (8 GB VRAM):
- TensorRT-LLM BF16 profile: requested 9 GB during engine build → `OutOfMemory`
- vLLM BF16 profile: model weights alone consumed 7.56 GB → no room for inference buffers → `CUDA out of memory`

NIM only offers BF16 profiles for this model. No quantized option. NIM requires ~16 GB+ VRAM for Nemotron 4B.

#### Actual setup: Ollama

Ollama serves the Q4_K_M quantized version which fits comfortably in 5 GB VRAM.

```bash
# Update Ollama to latest (v0.20.0+ required for nemotron-3-nano)
curl -fsSL https://ollama.com/install.sh | sh

# Pull the model (2.8 GB download)
ollama pull nemotron-3-nano:4b

# Verify it works
curl -s http://localhost:11434/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"nemotron-3-nano:4b","messages":[{"role":"user","content":"hello"}],"max_tokens":32}'
```

VRAM usage after model load: **~4.9 GB / 8.2 GB** (3.3 GB headroom).

#### policy.json changes (already applied)

```json
"memory_model": {
  "value": "nemotron-3-nano:4b",
  "reason": "NVIDIA Nemotron Nano 4B via local Ollama. Hybrid Mamba-Transformer, Q4_K_M quantization, ~5GB VRAM on RTX 4060."
},
"memory_base_url": {
  "value": "http://localhost:11434/v1",
  "reason": "Local Ollama serving Nemotron Nano 4B. OpenAI-compatible API. Zero cost, no internet dependency for memory ops."
}
```

**Zero code changes needed.** `memory/llm.py` already supports custom `base_url` and sets `api_key="ollama"` for local endpoints.

#### Verified results

Test session `nvidia-test` confirmed:
- Decision layer → GPT-5.4 via `api.openai.com` (unchanged)
- Memory classification → Nemotron Nano 4B via `localhost:11434` (local, 200 OK)
- Classification quality on first two test turns:
  - Simple math query → `type: "ignore"`, `importance: 0.0` (correct)
  - Refactoring request → `type: "project"`, `importance: 0.9`, `promotion_candidate: true` (correct)
- JSON mode works correctly — `content` field contains the JSON, `reasoning` field is separate

#### Classification quality validation (30 turns, April 3 2026)

Test: `tests/nemotron-compare/compare_classifier.py` — ran same 30 real conversation turns through both models.

**Initial run (original prompt):**
- memory_type: 73%, importance: 67%, promotion: 67%, full: 57%
- Issue: Nemotron over-classified — marked casual requests as project/system

**After prompt calibration (added explicit ignore examples):**
- memory_type: **73%**, importance: **77%**, promotion: **87%**, full: **67%**
- Prompt changes applied to `memory/engine/classifier.py`

**Analysis of remaining disagreements:**
- All mismatches are on borderline turns (e.g. "explain this formula", "project structure")
- Nemotron tends to store slightly more (project vs ignore on ambiguous turns)
- No critical misses: every truly important turn (bugs, architecture, features) was classified correctly by both models
- Over-storing is a safe failure mode — better than losing important context

**Verdict: ACCEPTABLE.** The 73% type agreement understates quality because disagreements are on genuinely ambiguous turns. The high promotion agreement (87%) means long-term memory decisions are reliable. Keeping Nemotron for memory classification.

**Latency:** Nemotron avg 3.4s vs GPT avg 0.7s — Nemotron is ~5x slower but runs in background (no user impact).

#### Compression validation

Still pending. Compression triggers after 30+ total entries in a session (COMPRESS_BATCH_SIZE=10 beyond the 20-entry raw window). Will validate naturally as conversations accumulate.

#### Future: NIM when hardware allows

NIM becomes viable with 16+ GB VRAM (RTX 4090 or better). It provides TensorRT-optimized inference, better throughput, and proper health/metrics endpoints. Keep the Docker + NVIDIA Container Toolkit setup (already installed) for future use.

---

### Phase 2: Verification Layer

**Goal:** Add output verification to the pipeline. Close the supervisor loop: Execute → Verify → Decide.

**Risk:** Low. Pure Python, no LLM needed for v1. Non-blocking — verification result is informational until you choose to act on it.

#### Step 1 — Add VerificationResult to schemas.py

```python
class VerificationResult(BaseModel):
    """Output quality check — runs after executor, before response."""
    passed: bool
    quality_score: float = Field(ge=0.0, le=1.0)
    issues: list[str] = Field(default_factory=list)
    recommendation: str = Field(
        description="'accept' | 'retry' | 'escalate'"
    )
```

#### Step 2 — Create verifier.py

Pure Python heuristic checks (no LLM needed for v1):

```python
async def verify(decision, constraint, execution) -> VerificationResult:
    issues = []
    score = 1.0

    # Empty or trivial output
    if not execution.output or len(execution.output.strip()) < 10:
        issues.append("empty_or_trivial_output")
        score -= 0.5

    # TOOL mode but no tool actually ran
    if decision.mode == "tool" and not execution.capability_used:
        issues.append("tool_mode_no_capability")
        score -= 0.3

    # Low decision confidence
    if decision.confidence < 0.4:
        issues.append("low_decision_confidence")
        score -= 0.2

    # Constraint blocked but executor still produced output (sanity check)
    if not constraint.allowed and execution.success:
        issues.append("constraint_blocked_but_executed")
        score -= 0.4

    recommendation = "accept" if score > 0.7 else "retry" if score > 0.4 else "escalate"

    return VerificationResult(
        passed=len(issues) == 0,
        quality_score=max(0.0, score),
        issues=issues,
        recommendation=recommendation,
    )
```

#### Step 3 — Wire into brain.py

After `execute()`, before building `PipelineTrace`:

```python
verification = await verify(decision, constraint, execution)
# trace.verification = verification  (add field to PipelineTrace)
```

#### Step 4 — Add verification policy to policy.json

```json
"verification": {
  "enabled": true,
  "min_quality_score": 0.7,
  "max_retries": 1,
  "escalation_action": "clarify",
  "provisional": true,
  "reason": "Output quality gate. If score < min, retry once or escalate to user."
}
```

#### Step 5 — Act on verification (optional, after testing)

When `recommendation == "retry"` and retries < max_retries:
- Re-run executor with modified prompt ("Your previous answer was flagged for: {issues}. Please improve.")
- If retry also fails verification → escalate (return clarify to user)

This is the loop closer: Execute → Verify → Retry or Accept.

---

### Phase 3: Policy Profiles

**Goal:** Clean switching between local NIM, cloud OpenAI, and offline mode without editing policy.json.

**Risk:** Very low. Small utility change in policy_loader.py.

#### Step 1 — Implement profile loading in policy_loader.py

```python
def load_policy(profile: str | None = None) -> dict:
    base = _load_json("policy.json")
    if profile:
        override_path = f"policy.{profile}.json"
        if os.path.exists(override_path):
            override = _load_json(override_path)
            return _deep_merge(base, override)
    return base
```

Profile selected via environment variable:
```bash
AP_POLICY_PROFILE=local uvicorn main:app --reload
```

#### Step 2 — Create profile files

**policy.local.json** — memory on local NIM:
```json
{
  "llm_parameters": {
    "memory_base_url": { "value": "http://localhost:8001/v1" },
    "memory_model": { "value": "nemotron-3-nano-4b" }
  }
}
```

**policy.offline.json** — everything local (degraded quality, zero cost):
```json
{
  "llm_parameters": {
    "llm_base_url": { "value": "http://localhost:8001/v1" },
    "decision_model": { "value": "nemotron-3-nano-4b" },
    "memory_base_url": { "value": "http://localhost:8001/v1" },
    "memory_model": { "value": "nemotron-3-nano-4b" }
  }
}
```

**Note:** Offline mode uses Nano 4B for decisions too — quality will drop significantly for complex intent classification. This is an emergency fallback, not default operation.

#### Step 3 — Add NIM health check

In `brain.py` or `main.py` startup, check if NIM is reachable when profile requires it:

```python
async def check_nim_health(base_url: str) -> bool:
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{base_url.rstrip('/v1')}/v1/health/ready", timeout=5)
            return r.status_code == 200
    except Exception:
        return False
```

If NIM is down and profile expects it → log warning, fall back to OpenAI (or fail clearly).

---

### Phase 4: Research Depth Routing

**Goal:** When AP detects a research-heavy query, execute multi-step tool calls instead of a single search-and-synthesize.

**Risk:** Medium. Touches decision layer prompts and executor logic. Implement only when you have concrete research use cases.

#### Step 1 — Extend DecisionResult

Add optional field:
```python
research_depth: str | None = Field(
    default=None,
    description="'shallow' | 'deep' | None. Set when mode=TOOL and task needs research."
)
```

Update decision system prompt to classify research queries.

#### Step 2 — Extend executor TOOL handling

When `research_depth == "deep"`:
1. Break query into sub-questions (LLM call)
2. Execute multiple tool calls (search per sub-question)
3. Synthesize results into structured report with citations
4. Verify citations match retrieved content

When `research_depth == "shallow"` or None:
- Current behavior (unchanged)

#### Step 3 — Add research policy

```json
"research": {
  "shallow_max_tool_calls": 3,
  "deep_max_tool_calls": 10,
  "deep_max_llm_turns": 8,
  "citation_verification": true,
  "provisional": true,
  "reason": "Bounds for research depth modes. Prevents unbounded research loops."
}
```

---

### Phase 5: Supervisor Agent Loop (Plan → Execute → Verify → Repeat)

**Goal:** Turn AP from a single-request system into an autonomous task executor. AP becomes the supervisor that decomposes complex goals into subtasks, delegates to workers (Cursor, terminal, browser, filesystem), verifies each result, and iterates until Done(M, W, D) is satisfied.

**Risk:** High. Most complex change to AP. But this is what makes AP an autonomous operating system vs a chat assistant.

**Dependencies:** Phase 1 (done), Phase 2 (done), Phase 3 (done). Phase 4 (research depth) is absorbed into this phase — deep research becomes one type of plan that the supervisor can execute.

**NVIDIA patterns adopted (concepts only, no framework dependencies):**

| Pattern | Source | How AP uses it |
|---------|--------|---------------|
| Plan-then-execute | NeMo Reasoning Agent | GPT generates structured plan JSON upfront, AP executes step by step |
| Verify after every step | NeMo ReAct config (`max_iterations`, `tool_call_max_retries`) | Extend Phase 2 verifier with per-subtask retry bounds |
| Supervisor-Worker | NemoClaw multi-agent | AP = supervisor (plans, verifies). Cursor/terminal/browser = workers (execute) |
| Separate planner from executor context | AI-Q Blueprint | Plan in one LLM call, execute each step in separate calls. Prevents context pollution |
| Parallel independent subtasks | Agent Performance Primitives | Run non-dependent subtasks concurrently (future optimization) |

#### Step 5.1 — Plan schema and decomposer

Add plan schemas to `schemas.py`:

```python
class SubTask(BaseModel):
    """Single step in an execution plan."""
    id: str                          # e.g. "step_1"
    description: str                 # what to do
    tool: str                        # which worker: "cursor" | "terminal" | "browser" | "filesystem" | "llm"
    tool_args: dict[str, Any] = {}   # arguments for the worker
    done_criteria: str               # how to verify this step is complete
    depends_on: list[str] = []       # step IDs that must complete first
    status: str = "pending"          # pending | running | passed | failed | skipped
    result: str = ""                 # output from execution
    retries: int = 0                 # how many times this step has been retried

class ExecutionPlan(BaseModel):
    """Structured plan for a multi-step task."""
    plan_id: str
    goal: str                        # the original user request
    why: str                         # W — purpose
    done: str                        # D — overall definition of done
    subtasks: list[SubTask]
    status: str = "active"           # active | completed | failed | cancelled
    current_step: int = 0
```

Create `planner.py` — uses GPT to decompose a task:

```python
async def decompose(task: str, why: str, done: str, available_tools: list[str]) -> ExecutionPlan:
    """GPT generates a structured execution plan from a high-level goal.
    
    The planner LLM call is SEPARATE from execution calls (AI-Q pattern).
    This prevents plan tokens from polluting executor context.
    """
    # System prompt tells GPT: you are a project planner for an AI OS.
    # Given a goal, Why, and Done criteria, produce a JSON plan.
    # Each subtask must specify which tool to use and how to verify it.
    ...
```

#### Step 5.2 — Plan executor loop

Extend `brain.py` to handle PLAN and EXECUTE modes:

```python
async def execute_plan(plan: ExecutionPlan, request: TaskRequest) -> ExecutionPlan:
    """Iterate through subtasks: execute → verify → next.
    
    For each subtask:
        1. Check dependencies are met
        2. Decision → Constraint → Execute (existing pipeline)
        3. Verify result against subtask.done_criteria
        4. If failed and retries < max → adjust task, retry
        5. If failed and retries exhausted → mark failed, ask user
        6. If passed → mark done, move to next
        7. After all subtasks → verify overall Done(D)
    """
    ...
```

Key config in `policy.json`:

```json
"supervisor": {
  "enabled": true,
  "max_subtasks": 20,
  "max_retries_per_subtask": 2,
  "max_total_iterations": 50,
  "require_approval_before_execute": true,
  "auto_execute_after_approval": true,
  "provisional": true,
  "reason": "Bounds for autonomous plan execution. Prevents runaway loops."
}
```

#### Step 5.3 — Plan state persistence

Create `plan_store.py` — persists plan state to disk:

```
~/.ap/plans/
  ├── {plan_id}.json          # full plan with status
  └── {plan_id}.log           # execution log for debugging
```

Plans survive server restarts. User can resume interrupted plans.

#### Step 5.4 — Cursor CLI bridge

New worker that sends coding tasks to Cursor:

```python
async def cursor_execute(task: str, working_dir: str) -> str:
    """Send a coding task to Cursor CLI and return the result.
    
    Uses cursor CLI or Cursor's API to:
    - Open a file/project
    - Send a natural language instruction
    - Wait for completion
    - Read back the result (files changed, output)
    """
    ...
```

This is the code-writing worker. AP never writes code directly — it delegates to Cursor and verifies the output.

#### Step 5.5 — Terminal executor

Enable `system.execute` capability with sandboxing:

```python
async def terminal_execute(command: str, working_dir: str, timeout: int = 60) -> str:
    """Run a shell command with safety bounds.
    
    Sandboxing rules (from policy.json):
    - Allowlisted commands only (npm, python, pip, git, make, etc.)
    - Working directory restricted to project folder
    - Timeout enforced
    - Output captured and returned
    """
    ...
```

Used for: `npm install`, `npm test`, `python -m pytest`, `npm run build`, etc.

#### Step 5.6 — Visual verification

Use existing browser.extract + screen vision to verify UI output:

```python
async def verify_visual(url: str, expected: str) -> VerificationResult:
    """Navigate to URL, screenshot, check if it matches expectations.
    
    Uses browser MCP to navigate and extract, plus GPT vision
    to evaluate whether the rendered UI matches the expected behavior.
    """
    ...
```

#### Step 5.7 — Retry with adjustment

When a subtask fails verification:

```python
# Executor gets failure context:
"Your previous attempt failed verification.
Issue: test_suite_failed
Details: 3 of 12 tests failed (test_api_auth, test_api_rate_limit, test_api_timeout)
Previous approach: wrote auth middleware without timeout handling.
Adjust your approach and fix the failing tests."
```

The supervisor doesn't guess what went wrong — it passes the failure data to the worker and lets it figure out the fix.

#### Phase 5 execution order

```
5.1 → Plan schema + decomposer (GPT generates plans)
5.2 → Plan executor loop (iterate through subtasks)
5.3 → Plan state persistence (survive restarts)
5.4 → Cursor CLI bridge (code-writing worker)
5.5 → Terminal executor (shell commands)
5.6 → Visual verification (browser + screen vision)
5.7 → Retry with adjustment (failure context feedback)
```

Steps 5.1-5.3 are the core — they give AP the ability to plan and execute autonomously. Steps 5.4-5.7 add worker capabilities incrementally.

#### Why Phase 4 (Research Depth) is absorbed into Phase 5

Phase 4 was about adding `research_depth` to the decision layer for shallow/deep research routing. With Phase 5, research becomes just another type of plan:

```
User: "Research Rust vs Go for web APIs"
  ↓
Planner decomposes into subtasks:
  step_1: web.search "Rust web framework benchmarks 2026" (tool: web.search)
  step_2: web.search "Go HTTP server performance comparison" (tool: web.search)
  step_3: web.search "Rust vs Go developer productivity" (tool: web.search)
  step_4: llm "Synthesize findings into comparison table" (tool: llm)
  step_5: llm "Verify citations match search results" (tool: llm)
```

The supervisor loop handles the multi-step execution, verification, and retry — no need for a separate `research_depth` field in the decision layer. Phase 4's goal is achieved as a natural consequence of Phase 5.

---

## Local vs Cloud Strategy

### RTX 4060 (8 GB VRAM) — Current Hardware

| Component | Where | Model | Why | Status |
|-----------|-------|-------|-----|--------|
| Decision | Cloud (OpenAI API) | GPT-5.4 | Critical path. 4B can't match semantic reasoning | Running |
| Executor text gen | Cloud (OpenAI API) | GPT-5.4 | User-facing output. Quality matters | Running |
| Memory classifier | **Local (Ollama)** | Nemotron Nano 4B | 73% type match, 87% promotion match vs GPT. $0 cost | ✅ Done |
| Memory compressor | Cloud (OpenAI API) | GPT-5.4-mini | Nemotron failed multi-chunk merge (hallucinated, over-compressed) | ✅ Reverted |
| Memory promoter | Cloud (OpenAI API) | GPT-5.4-mini | Promotion affects main.md — needs real reasoning | Running |
| Verification | **Local (Python)** | No model needed | Pure heuristic checks in v1 | ✅ Done |
| Supervisor/Planner | Cloud (OpenAI API) | GPT-5.4 | Plan decomposition needs strong reasoning | Phase 5 |

### VRAM Budget

```
RTX 4060 total:     8 GB
Nemotron Q4_K_M:   ~5 GB
Headroom:           3 GB  (enough for OS/desktop GPU usage)
```

Mamba architecture advantage: memory stays flat as context grows (no KV cache). Safe for long compression inputs.

### Future Hardware Upgrades

| GPU | What It Opens Up |
|-----|------------------|
| RTX 4090 (24 GB) | Nemotron Nano 30B-A3B (Q4 quantized) — viable for decision layer |
| 2× RTX 4090 (48 GB) | Nemotron 30B full precision — strong local reasoning |
| A100/H100 (80 GB) | Full Nemotron 30B + separate Nano 4B for memory simultaneously |

### Offline Mode

With Ollama + Nemotron Nano 4B, AP can work without internet:

```
Offline AP (AP_POLICY_PROFILE=offline):
  Decision   → Nemotron Nano 4B (quality drops, but functional for simple tasks)
  Executor   → Nemotron Nano 4B (shorter, less polished answers)
  Classifier → Nemotron Nano 4B (unchanged — already local)
  Compressor → Nemotron Nano 4B (compression quality drops significantly)
  Promoter   → Nemotron Nano 4B (risky — may hallucinate on promotions)
  Tools      → Only local: filesystem, code analysis, git, terminal
  No:          web.search, browser.*, computer.use
```

Emergency fallback — not default operation.

---

## Risks and Limitations

### Hardware Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| VRAM contention (Ollama + other GPU workloads) | Ollama crashes or OOM | Monitor VRAM. Ollama unloads idle models after timeout |
| Ollama cold start (~5-15s first inference) | First classification after model unload is slow | Ollama keeps model loaded for 5min by default. Health check on AP startup ✅ |
| Quantization quality loss (Q4_K_M) | Classification accuracy drops | Tested: 73% type match, 87% promotion match — acceptable for classification. Not for compression |

### Complexity Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Ollama dependency for classifier | Extra service to manage | Ollama is optional. If `classifier_base_url` is null, AP falls back to OpenAI. No hard dependency |
| Verification layer scope creep | Over-engineering quality checks | Start with pure Python heuristics ✅. Add LLM-based verification only if heuristics aren't enough |
| Adopting too much NeMo/AI-Q | Replaces AP architecture | Only adopt patterns and concepts. No NeMo pip dependency. No LangGraph. No Dask |
| Supervisor loop runaway | Infinite loop burns tokens/time | Hard bounds in policy.json: max_subtasks, max_retries_per_subtask, max_total_iterations |
| Plan quality depends on GPT | Bad plans waste execution time | Require user approval before execution (configurable). Verify after each step |

### Quality Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Nano 4B classification accuracy vs GPT-5.4-mini | Wrong memory_type or importance scores | Tested: 73% type, 87% promotion agreement. Over-storing bias is safe ✅ |
| Compression: Nemotron 4B can't do it | Tested and confirmed — hallucinated timelines, over-compressed | Reverted to GPT-5.4-mini for compression/promotion ✅ |
| Supervisor plans too many/too few subtasks | Under-decomposed tasks fail, over-decomposed waste time | GPT is good at structured decomposition. Policy bounds limit worst case |
| Workers fail silently | AP thinks step passed when it didn't | Phase 2 verifier checks every step. Terminal output captured. Test results parsed |

---

## What NOT to Use

| Tool | Why Skip |
|------|----------|
| Nemotron 3 Super 120B | Needs 8× H100. GPT-5.4 via API already covers frontier reasoning |
| NeMo Agent Toolkit (full pip install) | Would replace AP's decision→constraint→execute pipeline. Architecture violation |
| NeMo workflow engine (ReAct, ReWOO agents) | AP has its own agent loop. Don't add a second one |
| AI-Q infrastructure (Dask, PostgreSQL, LangGraph) | Enterprise-scale. AP is single-user. Overkill |
| Nemotron VoiceChat | No voice interface in AP |
| Nemotron Content Safety | AP's policy.json + constraint layer handles safety through permissions |
| NVIDIA AI Workbench | GUI for model experimentation. Not relevant for AP's programmatic approach |

---

## Priority Order

```
Phase 1 → Nemotron Nano 4B for classification (via Ollama)     ✅ DONE
           Local classifier: $0 cost, 73%/87% accuracy vs GPT.
           Compression/promotion stayed on GPT (Nemotron failed merge tests).

Phase 2 → Verification layer                                   ✅ DONE
           Heuristic output quality gate: accept / retry / escalate.
           Pure Python. No new dependencies.

Phase 3 → Policy profiles                                      ✅ DONE
           AP_POLICY_PROFILE=local|offline environment switching.
           Deep merge overlays on policy.json.

Phase 4 → (Absorbed into Phase 5)                              ✅ DONE
           Research depth routing is now a plan type in the supervisor loop.
           No separate implementation needed.

Phase 5 → Supervisor Agent Loop                                 ✅ DONE
           AP is an autonomous task executor.
           Plan → Approve → Execute → Verify → Adjust → Repeat.
           Workers: terminal, browser, filesystem, LLM.
           Living project.md documentation. SSE progress streaming.

Phase 6 → Foundation Hardening                                  ✅ DONE
           Approval gate, verification escalation, filesystem.delete,
           terminal denylist, SSE streaming, request tracing, core tests,
           MCP error unification, API auth, policy cleanup, prompt composition.
```

---

## Architecture After All Phases

```
User → API → Brain Pipeline
               │
               ├── Single-request path (existing):
               │    ├── Retrieve Memory
               │    ├── Decision (GPT-5.4 via OpenAI API)
               │    ├── Constraint (Python rules — unchanged)
               │    ├── Executor (GPT-5.4 via OpenAI API)
               │    └── Verification (heuristic) ✅ Phase 2
               │
               ├── Multi-step path (Phase 5):
               │    ├── Planner (GPT-5.4 — separate context from executor)
               │    │    └── Decomposes goal → SubTask[]
               │    ├── Plan Executor Loop:
               │    │    ├── For each subtask:
               │    │    │    ├── Decision → Constraint → Execute (reuses existing pipeline)
               │    │    │    ├── Verify subtask result
               │    │    │    └── Retry with adjustment if failed
               │    │    └── Verify overall Done(D)
               │    ├── Workers:
               │    │    ├── Cursor CLI (code writing)
               │    │    ├── Terminal (shell commands)
               │    │    ├── Browser + Vision (UI verification)
               │    │    ├── Filesystem (read/write files)
               │    │    └── LLM (reasoning, synthesis)
               │    └── Plan Store (~/.ap/plans/)
               │
               └── Background: Memory Engine
                    ├── Classifier → Ollama local → Nemotron 4B ($0) ✅ Phase 1
                    ├── Compressor → OpenAI → GPT-5.4-mini ✅ Phase 1 (reverted)
                    └── Promoter → OpenAI → GPT-5.4-mini

Config:
  ├── policy.json (base)
  ├── policy.local.json (classifier on Ollama) ✅ Phase 3
  └── policy.offline.json (everything local) ✅ Phase 3

Infrastructure:
  ├── OpenAI API (cloud) → Decision + Executor + Compression + Promotion + Planning
  ├── Ollama (local, RTX 4060) → Classification only
  └── AP FastAPI (local) → Brain pipeline + Supervisor loop + Plan store
```

**What stays the same:**
- AP Core = Supervisor
- Cursor = Worker
- Markdown = Source of truth
- decision.py → constraint.py → executor.py = unchanged pipeline
- policy.json = single governance source
- Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )

**What improves:**
- Classification runs locally (cost = $0) ✅
- Supervisor loop has verification (Execute → Verify → Decide) ✅
- Clean environment switching (profiles) ✅
- AP can decompose complex goals into plans and execute them autonomously (Phase 5)
- Workers extend AP's reach: code writing, terminal, browser, file system
- Research queries handled naturally as multi-step plans (Phase 4 absorbed)
