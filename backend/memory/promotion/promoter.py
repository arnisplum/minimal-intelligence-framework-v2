"""
Promoter — move information between memory layers when criteria are met.

Promotion paths (from spec):
    A. Raw Chat -> Compact Chat           (via compressor)
    B. Compact Chat -> Project main.md    (decisions become working truth)
    C. Compact Chat -> linked_files.md    (file references)
    D. Timeline -> Preferences/Routines   (repeated patterns)
    E. System Scan -> Capabilities        (environment awareness)
    F. Project History -> Compact History  (past phases)

Promotion criteria:
    - repeated
    - changes future decisions
    - defines current truth
    - likely to matter again
    - project-important
    - stable user preference
    - reusable workflow
    - user explicitly asked to save
"""

from __future__ import annotations

import logging

from memory.engine.classifier import Classification
from memory.engine.observer import Observation
from memory.mem_config import PROMOTION_IMPORTANCE_THRESHOLD

logger = logging.getLogger(__name__)

_PROMOTE_SYSTEM_PROMPT = """You are a memory promotion engine.

Given an observation classified as a promotion candidate, decide what to promote.

You will receive:
- The observation details
- The classification
- The current project main.md content

Respond with JSON:
{
  "promote_to_main": true/false,
  "main_addition": "text to append to main.md (empty if not promoting)",
  "promote_to_linked_files": true/false,
  "linked_file_entry": "markdown entry for linked_files.md (empty if not)",
  "reasoning": "why you made this decision"
}

Rules:
- Only promote if it clearly improves future decision-making
- Do not promote one-time signals or temporary information
- Prefer concise, durable facts over verbose descriptions
- A decision or direction change is almost always worth promoting
- A file reference is worth promoting if the file is important to the project
"""


async def check_and_promote(
    obs: Observation,
    cls: Classification,
    project: str | None = None,
) -> None:
    """Check if an observation should be promoted and execute promotion."""

    if not cls.promotion_candidate:
        return

    if cls.importance < PROMOTION_IMPORTANCE_THRESHOLD:
        logger.debug("Below promotion threshold (%.2f < %.2f)", cls.importance, PROMOTION_IMPORTANCE_THRESHOLD)
        return

    from memory.llm import llm_json
    from memory.storage.project import get_main, set_main, get_linked_files, set_linked_files

    current_main = get_main(project)

    user_prompt = (
        f"Observation:\n"
        f"  User: {obs.user_input}\n"
        f"  Intent: {obs.intent_summary}\n"
        f"  Mode: {obs.mode_used}\n"
        f"  Output: {obs.ai_output[:500]}\n"
        f"  Classification: type={cls.memory_type}, importance={cls.importance}\n"
        f"  Summary: {cls.summary}\n\n"
        f"Current main.md:\n{current_main[:2000]}"
    )

    data = await llm_json(_PROMOTE_SYSTEM_PROMPT, user_prompt)
    if not data:
        return

    if data.get("promote_to_main") and data.get("main_addition"):
        addition = data["main_addition"].strip()
        updated = current_main.rstrip() + "\n\n" + addition + "\n"
        set_main(updated, project)
        logger.info("Promoted to main.md: %s", addition[:80])

    if data.get("promote_to_linked_files") and data.get("linked_file_entry"):
        entry = data["linked_file_entry"].strip()
        current_links = get_linked_files(project)
        updated = current_links.rstrip() + "\n\n" + entry + "\n"
        set_linked_files(updated, project)
        logger.info("Promoted to linked_files.md: %s", entry[:80])
