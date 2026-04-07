"""
Token Tracker unit tests — verifies accumulation, cost estimation, and snapshot.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import MagicMock

from token_tracker import TokenTracker, create_tracker


class TestTokenTracker:
    def test_record_adds_tokens(self):
        t = TokenTracker()
        usage = MagicMock(prompt_tokens=100, completion_tokens=50, total_tokens=150)
        t.record(usage, model="gpt-5.4", label="test")
        assert t.prompt_tokens == 100
        assert t.completion_tokens == 50
        assert t.total_tokens == 150
        assert t.call_count == 1

    def test_record_accumulates(self):
        t = TokenTracker()
        u1 = MagicMock(prompt_tokens=100, completion_tokens=50, total_tokens=150)
        u2 = MagicMock(prompt_tokens=200, completion_tokens=80, total_tokens=280)
        t.record(u1, model="gpt-5.4", label="first")
        t.record(u2, model="gpt-5.4", label="second")
        assert t.prompt_tokens == 300
        assert t.completion_tokens == 130
        assert t.total_tokens == 430
        assert t.call_count == 2

    def test_record_none_safe(self):
        t = TokenTracker()
        t.record(None, model="gpt-5.4")
        assert t.total_tokens == 0
        assert t.call_count == 0

    def test_cost_estimation(self):
        pricing = {"gpt-5.4": {"input": 2.00, "output": 8.00}}
        t = TokenTracker(_pricing=pricing)
        usage = MagicMock(prompt_tokens=1_000_000, completion_tokens=500_000, total_tokens=1_500_000)
        t.record(usage, model="gpt-5.4")
        assert t.estimated_cost_usd == pytest.approx(6.0)

    def test_cost_unknown_model(self):
        pricing = {"gpt-5.4": {"input": 2.00, "output": 8.00}}
        t = TokenTracker(_pricing=pricing)
        usage = MagicMock(prompt_tokens=1000, completion_tokens=500, total_tokens=1500)
        t.record(usage, model="unknown-model")
        assert t.estimated_cost_usd == 0.0

    def test_snapshot_structure(self):
        pricing = {"gpt-5.4": {"input": 2.00, "output": 8.00}}
        t = TokenTracker(_pricing=pricing)
        usage = MagicMock(prompt_tokens=500, completion_tokens=200, total_tokens=700)
        t.record(usage, model="gpt-5.4", label="decision")

        snap = t.snapshot()
        assert snap["prompt_tokens"] == 500
        assert snap["completion_tokens"] == 200
        assert snap["total_tokens"] == 700
        assert snap["call_count"] == 1
        assert "estimated_cost_usd" in snap
        assert len(snap["per_call"]) == 1
        assert snap["per_call"][0]["label"] == "decision"

    def test_snapshot_empty(self):
        t = TokenTracker()
        snap = t.snapshot()
        assert snap["total_tokens"] == 0
        assert snap["call_count"] == 0
        assert "per_call" not in snap
        assert "estimated_cost_usd" not in snap

    def test_per_call_tracks_each(self):
        t = TokenTracker()
        u1 = MagicMock(prompt_tokens=100, completion_tokens=50, total_tokens=150)
        u2 = MagicMock(prompt_tokens=200, completion_tokens=80, total_tokens=280)
        t.record(u1, model="gpt-5.4", label="decision")
        t.record(u2, model="gpt-5.4", label="executor")
        assert len(t.per_call) == 2
        assert t.per_call[0]["model"] == "gpt-5.4"
        assert t.per_call[1]["label"] == "executor"


class TestCreateTracker:
    def test_creates_with_pricing(self):
        tracker = create_tracker()
        assert isinstance(tracker, TokenTracker)
