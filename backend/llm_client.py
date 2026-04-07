"""
Shared AsyncOpenAI client — default singleton plus request-scoped routes.

Default path: one client from PolicyLLM.llm_base_url + OPENAI_API_KEY (unchanged).

When TaskRequest.llm_provider is set, llm_provider_scope() installs a contextvar;
get_client() then returns a cached AsyncOpenAI for that route's base URL + API key
so concurrent default vs alternate-provider requests do not clash.
"""

from __future__ import annotations

import contextvars
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

_client: AsyncOpenAI | None = None
_routed_clients: dict[tuple[str | None, str], AsyncOpenAI] = {}


@dataclass(frozen=True)
class ResolvedLLMRoute:
    provider_id: str
    llm_base_url: str | None
    api_key: str
    decision_model: str
    executor_model: str | None = None
    planner_model: str | None = None
    thinking: bool = False


_llm_route_ctx: contextvars.ContextVar[ResolvedLLMRoute | None] = contextvars.ContextVar(
    "llm_route", default=None
)


def get_client() -> AsyncOpenAI:
    """Return AsyncOpenAI for the current context (routed or default singleton)."""
    route = _llm_route_ctx.get()
    if route is not None:
        return _get_routed_client(route.llm_base_url, route.api_key)

    global _client
    if _client is not None:
        return _client

    from config import settings
    from policy_loader import PolicyLLM

    kwargs: dict[str, Any] = {
        "api_key": settings.openai_api_key,
    }
    base_url = getattr(PolicyLLM, "llm_base_url", None)
    if base_url:
        kwargs["base_url"] = base_url

    _client = AsyncOpenAI(**kwargs)
    logger.info("Shared LLM client created (timeout=default)")
    return _client


def _get_routed_client(base_url: str | None, api_key: str) -> AsyncOpenAI:
    key = (base_url, api_key)
    existing = _routed_clients.get(key)
    if existing is not None:
        return existing
    kwargs: dict[str, Any] = {"api_key": api_key}
    if base_url:
        kwargs["base_url"] = base_url
    client = AsyncOpenAI(**kwargs)
    _routed_clients[key] = client
    logger.info(
        "Routed LLM client created for provider route (base_url=%s)",
        base_url or "OpenAI default",
    )
    return client


def effective_decision_model() -> str:
    """Model id for the decision layer for the active request."""
    route = _llm_route_ctx.get()
    if route is not None:
        return route.decision_model
    from policy_loader import PolicyLLM

    return PolicyLLM.decision_model


def effective_executor_model() -> str:
    """Model id for executor / agent loop for the active request.

    Falls back to decision_model when no executor_model is configured.
    """
    route = _llm_route_ctx.get()
    if route is not None:
        return route.executor_model or route.decision_model
    from policy_loader import PolicyLLM

    return PolicyLLM.decision_model


def effective_planner_model() -> str:
    """Model id for the supervisor planner for the active request.

    Falls back to decision_model when no planner_model is configured.
    """
    route = _llm_route_ctx.get()
    if route is not None:
        return route.planner_model or route.decision_model
    from policy_loader import PolicyLLM

    return PolicyLLM.decision_model


def effective_extra_body() -> dict[str, Any] | None:
    """Return provider-specific extra_body params (e.g. Qwen thinking).

    Returns None when the active provider has no special requirements.
    """
    route = _llm_route_ctx.get()
    if route is not None and route.thinking:
        return {"enable_thinking": True, "preserve_thinking": True}
    return None


def active_provider_uses_dashscope() -> bool:
    """True when the current request is routed to a DashScope API key (qwen / qwen36)."""
    route = _llm_route_ctx.get()
    if route is None:
        return False
    from policy_loader import get_llm_provider_spec

    spec = get_llm_provider_spec(route.provider_id)
    return spec is not None and spec.api_key_env == "dashscope"


@contextmanager
def llm_provider_scope(request: "TaskRequest"):
    """Set LLM route for the duration of a single pipeline run (sync context manager)."""
    from config import settings
    from policy_loader import get_llm_provider_spec

    pid = (request.llm_provider or "").strip() or None
    if not pid:
        yield
        return

    spec = get_llm_provider_spec(pid)
    if spec is None:
        raise ValueError(f"Unknown llm_provider: {pid!r}")

    if spec.api_key_env == "dashscope":
        api_key = settings.dashscope_api_key
        if not api_key:
            raise ValueError(
                "DASHSCOPE_API_KEY is not set (required for this llm_provider)"
            )
    else:
        api_key = settings.openai_api_key
        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY is not set (required for this llm_provider)"
            )

    route = ResolvedLLMRoute(
        provider_id=spec.provider_id,
        llm_base_url=spec.llm_base_url,
        api_key=api_key,
        decision_model=spec.decision_model,
        executor_model=spec.executor_model,
        planner_model=spec.planner_model,
        thinking=spec.thinking,
    )
    token = _llm_route_ctx.set(route)
    try:
        yield
    finally:
        _llm_route_ctx.reset(token)
