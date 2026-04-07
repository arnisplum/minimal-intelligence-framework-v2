"""
Token Tracker — accumulates LLM token usage across a single pipeline request.

Created per-request in brain.py, threaded through layers, and its snapshot
is attached to PipelineTrace for observability and cost tracking.

Pricing data comes from policy.json — never hardcoded here.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class TokenTracker:
    """Accumulates prompt/completion token counts and estimates cost."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    call_count: int = 0
    estimated_cost_usd: float = 0.0
    _pricing: dict[str, dict[str, float]] = field(default_factory=dict)
    per_call: list[dict[str, Any]] = field(default_factory=list)

    def record(self, usage: Any, *, model: str, label: str = "") -> None:
        """Record token usage from an OpenAI API response.

        Args:
            usage: The ``response.usage`` object (has prompt_tokens,
                   completion_tokens, total_tokens). None-safe.
            model: Model name for cost lookup.
            label: Optional human label (e.g. "decision", "agent_iter_3").
        """
        if usage is None:
            return

        try:
            pt = int(getattr(usage, "prompt_tokens", 0) or 0)
            ct = int(getattr(usage, "completion_tokens", 0) or 0)
            tt = int(getattr(usage, "total_tokens", 0) or 0) or (pt + ct)
        except (TypeError, ValueError):
            return

        self.prompt_tokens += pt
        self.completion_tokens += ct
        self.total_tokens += tt
        self.call_count += 1

        call_cost = self._estimate_cost(pt, ct, model)
        self.estimated_cost_usd += call_cost

        entry: dict[str, Any] = {
            "model": model,
            "prompt_tokens": pt,
            "completion_tokens": ct,
        }
        if label:
            entry["label"] = label
        if call_cost > 0:
            entry["cost_usd"] = round(call_cost, 6)
        self.per_call.append(entry)

    def _estimate_cost(self, prompt: int, completion: int, model: str) -> float:
        pricing = self._pricing.get(model)
        if not pricing:
            return 0.0
        input_rate = pricing.get("input", 0.0) / 1_000_000
        output_rate = pricing.get("output", 0.0) / 1_000_000
        return prompt * input_rate + completion * output_rate

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serialisable summary for PipelineTrace."""
        result: dict[str, Any] = {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "call_count": self.call_count,
        }
        if self.estimated_cost_usd > 0:
            result["estimated_cost_usd"] = round(self.estimated_cost_usd, 6)
        if self.per_call:
            result["per_call"] = self.per_call
        return result


def create_tracker() -> TokenTracker:
    """Create a TokenTracker with pricing loaded from policy.json."""
    try:
        from policy_loader import PolicyCostTracking
        pricing = PolicyCostTracking.pricing
    except Exception:
        pricing = {}
    return TokenTracker(_pricing=pricing)
