"""
Code Reasoning & Modification Intelligence.

Provides three capabilities built on existing code-awareness:

1. IMPLEMENTATION POINT DETECTION — locate where a change should go
2. CHANGE PLANNING — structured plans with files, functions, risks
3. DIFF GENERATION — unified diff output without automatic writes

All operations are read-only. No code is modified automatically.
The user must approve a plan before any execution.

Integration:
    The executor calls generate_change_plan() when mode=PLAN and
    the request involves code changes. The plan is returned to the
    user for review.
"""

from __future__ import annotations

import logging
from typing import Any

from llm_client import effective_decision_model, get_client
from policy_loader import PolicyPrompts
from code_awareness import (
    resolve_file_path,
    get_file_index,
    _match_subsystem,
    _SUBSYSTEMS,
)
from tool_executor import execute_tool

logger = logging.getLogger(__name__)


def _build_llm_client():
    return get_client()


# ---------------------------------------------------------------------------
# 1. Implementation Point Detection
# ---------------------------------------------------------------------------

async def find_implementation_points(feature_description: str) -> dict[str, Any]:
    """Locate the best files and functions to implement a feature.

    Uses code.analyze + code.read to understand existing structure,
    then uses LLM reasoning to recommend insertion points.

    Returns:
        {
            "success": True,
            "points": [
                {
                    "file": "backend/executor.py",
                    "location": "after _generate_tool_answer()",
                    "reason": "This is where tool results are processed..."
                },
                ...
            ],
            "new_files": ["backend/code_modification.py"],
            "reasoning": "The feature fits into the execution layer because..."
        }
    """
    file_index = get_file_index()

    subsystem = _match_subsystem(feature_description)
    relevant_files: list[str] = []

    if subsystem and subsystem in _SUBSYSTEMS:
        relevant_files = [f for f in _SUBSYSTEMS[subsystem]["key_files"] if f.endswith(".py")]
    else:
        keywords = [w.lower() for w in feature_description.split() if len(w) > 3]
        for f in file_index:
            if any(kw in f.lower() for kw in keywords):
                relevant_files.append(f)

    if not relevant_files:
        relevant_files = [
            f for f in file_index
            if f.startswith("backend/") and f.endswith(".py") and "__init__" not in f
        ][:10]

    file_summaries = []
    for f in relevant_files[:8]:
        analyze_result = await execute_tool("code.analyze", {"path": f})
        raw = analyze_result.get("result")
        summary = str(raw)[:800] if raw else "(could not analyze)"
        file_summaries.append(f"### {f}\n{summary}")

    context = "\n\n".join(file_summaries)

    client = _build_llm_client()
    try:
        response = await client.chat.completions.create(
            model=effective_decision_model(),
            temperature=0.3,
            messages=[
                {"role": "system", "content": _IMPLEMENTATION_SYSTEM_PROMPT},
                {"role": "user", "content": (
                    f"## Feature request\n{feature_description}\n\n"
                    f"## Project files (all)\n{chr(10).join(file_index)}\n\n"
                    f"## Analyzed files\n{context}"
                )},
            ],
        )
        return {
            "success": True,
            "result": response.choices[0].message.content or "",
        }
    except Exception:
        logger.exception("find_implementation_points LLM call failed")
        return {"success": False, "result": None, "error": "LLM call failed"}


_IMPLEMENTATION_SYSTEM_PROMPT = """\
You are a code architecture analyst for the AP project.

Given a feature description and analyzed project files, identify:

1. **Implementation points** — specific files and locations where code should be added or changed.
   For each point, give:
   - file path
   - location (function name, class, or "new section after X")
   - reasoning (why this is the right place)

2. **New files** — if the feature needs new modules, list them with reasoning.

3. **Overall reasoning** — explain the architectural fit in 2-3 sentences.

Rules:
- Be specific about function/class names, not just file names.
- Consider the three-layer architecture: Decision → Constraint → Execute.
- Consider the memory pipeline: observe → classify → route → write → compress → promote → retrieve.
- Prefer extending existing files over creating new ones.
- Identify potential conflicts with existing code.

Format your response as clear structured markdown."""


# ---------------------------------------------------------------------------
# 2. Change Planning
# ---------------------------------------------------------------------------

async def generate_change_plan(
    task: str,
    memory_context: str = "",
) -> dict[str, Any]:
    """Generate a structured change plan for a code modification request.

    Reads relevant files, analyzes structure, then uses LLM to produce
    a plan with:
        - files affected
        - functions/classes impacted
        - what will be added/changed
        - risks and edge cases
        - suggested implementation order

    Does NOT modify any files.
    """
    impl_points = await find_implementation_points(task)
    impl_analysis = impl_points.get("result", "")

    file_index = get_file_index()
    py_files = [f for f in file_index if f.endswith(".py") and "__init__" not in f]

    mentioned_files = []
    for f in py_files:
        basename = f.rsplit("/", 1)[-1].replace(".py", "")
        if basename.lower() in task.lower() or basename.lower() in str(impl_analysis).lower():
            mentioned_files.append(f)

    file_contents = {}
    for f in mentioned_files[:5]:
        read_result = await execute_tool("code.read", {"path": f})
        raw = read_result.get("result")
        content = ""
        if isinstance(raw, dict):
            content = raw.get("result", "") or ""
        elif isinstance(raw, str):
            content = raw
        if content:
            file_contents[f] = content[:3000]

    code_context = ""
    for path, content in file_contents.items():
        code_context += f"\n### {path}\n```python\n{content}\n```\n"

    client = _build_llm_client()
    try:
        response = await client.chat.completions.create(
            model=effective_decision_model(),
            temperature=0.3,
            messages=[
                {"role": "system", "content": _PLAN_SYSTEM_PROMPT},
                {"role": "user", "content": (
                    f"## Change request\n{task}\n\n"
                    f"## Implementation analysis\n{impl_analysis}\n\n"
                    f"## File contents\n{code_context}\n\n"
                    f"## Project file list\n{chr(10).join(file_index)}"
                    + (f"\n\n## Memory context\n{memory_context}" if memory_context else "")
                )},
            ],
        )
        plan_text = response.choices[0].message.content or ""
        return {
            "success": True,
            "plan": plan_text,
            "implementation_points": impl_analysis,
            "files_read": list(file_contents.keys()),
        }
    except Exception:
        logger.exception("generate_change_plan LLM call failed")
        return {"success": False, "plan": None, "error": "LLM call failed"}


_PLAN_SYSTEM_PROMPT = """\
You are a code modification planner for the AP project.

Given a change request, implementation analysis, and relevant source code,
produce a structured change plan.

## Plan format

### 1. Summary
One paragraph describing the change.

### 2. Files affected
For each file:
- **File:** path
- **Action:** modify | create | delete
- **Changes:**
  - What functions/classes are affected
  - What will be added, changed, or removed
  - Approximate line ranges if modifying

### 3. Implementation order
Numbered steps in the order they should be executed.
Dependencies between steps must be clear.

### 4. Risks and edge cases
- What could break
- What existing tests/behavior might be affected
- What assumptions are being made

### 5. Architecture alignment
Confirm the change fits the core formula:
Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )

If the change affects Decision, Constraint, or Execution layers, explain how.

Rules:
- Be specific about function names and line locations.
- Do NOT write actual code. Only describe what changes are needed.
- Identify ALL files that need to change, not just the obvious ones.
- Consider imports, schemas, prompts, policy, docs, and tests.
- Flag any governance concerns (per project rules, no silent hardcoding)."""


# ---------------------------------------------------------------------------
# 3. Diff Generation
# ---------------------------------------------------------------------------

async def generate_diff(
    task: str,
    plan: str,
    target_files: list[str] | None = None,
) -> dict[str, Any]:
    """Generate unified-diff-style output for planned changes.

    Reads the current content of affected files, then uses LLM to
    produce diffs showing exactly what would change.

    Does NOT write any files. Output is for review only.
    """
    if not target_files:
        target_files = _extract_files_from_plan(plan)

    file_contents = {}
    for f in target_files[:6]:
        resolution = resolve_file_path(f)
        resolved = resolution.get("resolved") or f
        read_result = await execute_tool("code.read", {"path": resolved})
        raw = read_result.get("result")
        content = ""
        if isinstance(raw, dict):
            content = raw.get("result", "") or ""
        elif isinstance(raw, str):
            content = raw
        if content:
            file_contents[resolved] = content

    if not file_contents:
        return {
            "success": False,
            "diff": None,
            "error": "Could not read any target files",
        }

    code_context = ""
    for path, content in file_contents.items():
        code_context += f"\n### {path}\n```\n{content}\n```\n"

    client = _build_llm_client()
    try:
        response = await client.chat.completions.create(
            model=effective_decision_model(),
            temperature=0.2,
            messages=[
                {"role": "system", "content": _DIFF_SYSTEM_PROMPT},
                {"role": "user", "content": (
                    f"## Change request\n{task}\n\n"
                    f"## Approved plan\n{plan}\n\n"
                    f"## Current file contents\n{code_context}"
                )},
            ],
        )
        diff_text = response.choices[0].message.content or ""
        return {
            "success": True,
            "diff": diff_text,
            "files_analyzed": list(file_contents.keys()),
        }
    except Exception:
        logger.exception("generate_diff LLM call failed")
        return {"success": False, "diff": None, "error": "LLM call failed"}


def _extract_files_from_plan(plan: str) -> list[str]:
    """Extract file paths mentioned in a plan."""
    files = []
    file_index = get_file_index()
    for f in file_index:
        if f in plan:
            files.append(f)
        else:
            basename = f.rsplit("/", 1)[-1]
            if basename in plan:
                files.append(f)
    return files[:6]


_DIFF_SYSTEM_PROMPT = """\
You are a diff generator for the AP project.

Given the change request, an approved plan, and current file contents,
produce unified diffs showing exactly what would change.

## Output format

For each file that needs changes, produce a unified diff:

```diff
--- a/backend/executor.py
+++ b/backend/executor.py
@@ -300,6 +300,15 @@ if mode == DecisionMode.PLAN:
     existing line
     existing line
+    new line
+    new line
     existing line
```

Rules:
- Use standard unified diff format with --- a/ and +++ b/ headers.
- Include enough context lines (3+) for each hunk to be unambiguous.
- Show real line numbers based on the current file content.
- For new files, show the entire content as additions.
- Be precise — the diff should be directly applicable.
- Do NOT include commentary outside the diff blocks.
- If a file needs multiple changes, show multiple hunks."""
