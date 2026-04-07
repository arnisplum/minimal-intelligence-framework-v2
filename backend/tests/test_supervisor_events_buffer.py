"""Supervisor events: per-plan replay buffer and clear_event_buffer."""

from __future__ import annotations

import asyncio

import pytest

import supervisor.events as ev


def _teardown_subscribers_and_buffers() -> None:
    for plan_id in list(ev._subscribers.keys()):
        for q in list(ev._subscribers.get(plan_id, [])):
            ev.unsubscribe(plan_id, q)
    ev._buffers.clear()


@pytest.fixture(autouse=True)
def _clean_event_state():
    yield
    _teardown_subscribers_and_buffers()


@pytest.mark.asyncio
async def test_emit_without_subscriber_replays_on_subscribe():
    ev.clear_event_buffer("plan-a")
    ev.emit("plan-a", "step", {"step_id": "s1", "status": "running"})
    q = ev.subscribe("plan-a")
    msg = await asyncio.wait_for(q.get(), timeout=2.0)
    assert msg["event"] == "step"
    assert msg["step_id"] == "s1"
    assert msg["status"] == "running"
    ev.unsubscribe("plan-a", q)


@pytest.mark.asyncio
async def test_clear_buffer_then_subscribe_replays_only_new_events():
    ev.clear_event_buffer("plan-b")
    ev.emit("plan-b", "step", {"step_id": "old"})
    ev.clear_event_buffer("plan-b")
    ev.emit("plan-b", "step", {"step_id": "new"})
    q = ev.subscribe("plan-b")
    msg = await asyncio.wait_for(q.get(), timeout=2.0)
    assert msg["step_id"] == "new"
    assert q.empty()
    ev.unsubscribe("plan-b", q)


@pytest.mark.asyncio
async def test_subscribe_empty_plan_then_emit_delivers_live():
    ev.clear_event_buffer("plan-c")
    q = ev.subscribe("plan-c")
    assert q.empty()
    ev.emit("plan-c", "plan_status", {"status": "active", "message": "go"})
    msg = await asyncio.wait_for(q.get(), timeout=2.0)
    assert msg["event"] == "plan_status"
    assert msg["status"] == "active"
    ev.unsubscribe("plan-c", q)


@pytest.mark.asyncio
async def test_replay_payloads_are_deep_copies():
    ev.clear_event_buffer("plan-d")
    nested = {"x": 1}
    ev.emit("plan-d", "step", {"payload": nested})
    q1 = ev.subscribe("plan-d")
    msg1 = await asyncio.wait_for(q1.get(), timeout=2.0)
    msg1["payload"]["x"] = 999
    q2 = ev.subscribe("plan-d")
    msg2 = await asyncio.wait_for(q2.get(), timeout=2.0)
    assert msg2["payload"]["x"] == 1
    ev.unsubscribe("plan-d", q1)
    ev.unsubscribe("plan-d", q2)
