"""
LLM helper for memory operations.

Two separate clients:
  1. Memory client — for compression and promotion (GPT by default).
  2. Classifier client — for classification only (local Nemotron by default).

All settings come from policy.json. The split exists because classification
(short input, structured JSON) works well on a small local model at $0 cost,
while compression/promotion need GPT-class reasoning for multi-chunk merge.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

_memory_client: AsyncOpenAI | None = None
_classifier_client: AsyncOpenAI | None = None


def _get_memory_client() -> AsyncOpenAI:
    """Return a dedicated AsyncOpenAI client for compression/promotion."""
    global _memory_client
    if _memory_client is not None:
        return _memory_client

    from config import settings
    from policy_loader import PolicyLLM

    kwargs: dict[str, Any] = {
        "timeout": PolicyLLM.memory_timeout,
    }

    base_url = PolicyLLM.memory_base_url
    if base_url:
        kwargs["base_url"] = base_url
        kwargs["api_key"] = "ollama"
    else:
        kwargs["api_key"] = settings.openai_api_key

    _memory_client = AsyncOpenAI(**kwargs)
    logger.info(
        "Memory LLM client created (base_url=%s, model=%s, timeout=%.0fs)",
        base_url or "OpenAI default",
        PolicyLLM.memory_model,
        PolicyLLM.memory_timeout,
    )
    return _memory_client


def _get_classifier_client() -> AsyncOpenAI:
    """Return a dedicated AsyncOpenAI client for classification."""
    global _classifier_client
    if _classifier_client is not None:
        return _classifier_client

    from config import settings
    from policy_loader import PolicyLLM

    kwargs: dict[str, Any] = {
        "timeout": PolicyLLM.memory_timeout,
    }

    base_url = PolicyLLM.classifier_base_url
    if base_url:
        kwargs["base_url"] = base_url
        kwargs["api_key"] = "ollama"
    else:
        kwargs["api_key"] = settings.openai_api_key

    _classifier_client = AsyncOpenAI(**kwargs)
    logger.info(
        "Classifier LLM client created (base_url=%s, model=%s, timeout=%.0fs)",
        base_url or "OpenAI default",
        PolicyLLM.classifier_model,
        PolicyLLM.memory_timeout,
    )
    return _classifier_client


def _get_model() -> str:
    from policy_loader import PolicyLLM
    return PolicyLLM.memory_model


def _get_classifier_model() -> str:
    from policy_loader import PolicyLLM
    return PolicyLLM.classifier_model


def _get_temperature() -> float:
    from policy_loader import PolicyLLM
    return PolicyLLM.memory_temperature


async def llm_json(system_prompt: str, user_prompt: str, tracker=None) -> dict[str, Any]:
    """Call LLM expecting a JSON response. Model/temp from policy.json."""
    client = _get_memory_client()
    model = _get_model()
    temp = _get_temperature()

    try:
        response = await client.chat.completions.create(
            model=model,
            temperature=temp,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )
        if tracker and response.usage:
            tracker.record(response.usage, model=model, label="memory_json")
        raw = response.choices[0].message.content or "{}"
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines)
        return json.loads(text)
    except Exception:
        logger.exception("Memory LLM call failed (model=%s)", model)
        return {}


async def llm_text(system_prompt: str, user_prompt: str, tracker=None) -> str:
    """Call LLM expecting a plain text response. Model/temp from policy.json."""
    client = _get_memory_client()
    model = _get_model()
    temp = _get_temperature()

    try:
        response = await client.chat.completions.create(
            model=model,
            temperature=temp,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        if tracker and response.usage:
            tracker.record(response.usage, model=model, label="memory_text")
        return response.choices[0].message.content or ""
    except Exception:
        logger.exception("Memory LLM call failed (model=%s)", model)
        return ""


async def llm_json_classifier(system_prompt: str, user_prompt: str, tracker=None) -> dict[str, Any]:
    """Call the classifier-specific LLM expecting a JSON response.

    Uses classifier_model/classifier_base_url from policy.json, which can
    point to a local Ollama instance while compression/promotion use GPT.
    """
    client = _get_classifier_client()
    model = _get_classifier_model()
    temp = _get_temperature()

    try:
        response = await client.chat.completions.create(
            model=model,
            temperature=temp,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )
        if tracker and response.usage:
            tracker.record(response.usage, model=model, label="memory_classifier")
        raw = response.choices[0].message.content or "{}"
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines)
        return json.loads(text)
    except Exception:
        logger.exception("Classifier LLM call failed (model=%s)", model)
        return {}
