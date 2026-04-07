# Qwen 3.5 Plus — Integration Plan for AP

This document maps **Alibaba Cloud Model Studio (DashScope)** model **Qwen 3.5 Plus** onto the existing AP backend: what is straightforward, where risks live, and which **provider-native features** are worth exploring later (without changing the three-layer pipeline).

**Official references (verify before production):**

- [Compatibility of OpenAI with DashScope](https://www.alibabacloud.com/help/en/model-studio/developer-reference/compatibility-of-openai-with-dashscope) — Chat Completions–compatible base URLs, regions, model IDs.
- [Qwen function calling](https://www.alibabacloud.com/help/en/model-studio/qwen-function-calling) — tool / function calling semantics.
- [OpenAI Responses API compatibility](https://www.alibabacloud.com/help/en/model-studio/compatibility-with-openai-responses-api) — separate surface; built-in tools.
- [Qwen code interpreter](https://www.alibabacloud.com/help/en/model-studio/qwen-code-interpreter) — Python sandbox via Responses-style API.

---

## 1. Goals

1. **A/B testing** — Same prompts and pipeline; swap provider/model to see whether failures are model, prompt, or infra.
2. **Optional cost / latency tradeoffs** — Qwen pricing and regions differ from OpenAI; validate on your workload.
3. **Future features** — DashScope’s **Responses API** and **built-in tools** (`code_interpreter`, `web_search`, etc.) are *not* required for parity with today’s AP path, but they are levers for new product behavior later.

### Implemented wiring (this repo)

- **Policy:** `policy.json` → `llm_providers` — ids **`qwen`** (`qwen3.5-plus`) and **`qwen36`** (`qwen3.6-plus`) share the same `llm_base_url` and **`api_key_env`: `dashscope`** (`DASHSCOPE_API_KEY`); only `decision_model` differs.
- **Env:** `DASHSCOPE_API_KEY` in [backend/config.py](backend/config.py) / `.env` (see [backend/.env.example](backend/.env.example)).
- **API:** Optional `llm_provider` on `TaskRequest` (`POST /process`, `/process/stream`, `/ask`). Invalid ids → 422; missing key for that provider → 400.
- **Runtime:** [backend/llm_client.py](backend/llm_client.py) — `llm_provider_scope()` + `get_client()` / `effective_decision_model()` so the default OpenAI singleton is not replaced when Qwen is used. [backend/brain.py](backend/brain.py) wraps the pipeline in that scope.
- **UI:** Header **Default** / **Qwen 3.5** / **Qwen 3.6** (persists in `sessionStorage`).

---

## 2. How AP Uses the LLM Today (Ground Truth)

| Area | API | Client | Policy fields | Notes |
|------|-----|--------|---------------|--------|
| Decision | `chat.completions.create` | `llm_client.get_client()` | `decision_model`, `decision_temperature`, `llm_base_url` | **`response_format={"type": "json_object"}`** — strict JSON decision payload. |
| Executor (direct / tool narration) | `chat.completions.create` (incl. streaming) | `get_client()` | same `decision_model`*, `executor_temperature` | No JSON mode on all paths; natural language output. |
| Agent loop | `chat.completions.create` with **`tools`**, **`tool_choice="auto"`** | `get_client()` | same `decision_model`*, `executor_temperature` | Multi-turn tool messages (`assistant` + `tool` roles). |
| Supervisor / planner | `chat.completions.create` | `get_client()` | `decision_model` | Decompose / replan / worker synthesis. |
| Memory (compress / promote / classify) | `chat.completions.create` | **Separate** clients in `memory/llm.py` | `memory_model`, `memory_base_url`, `classifier_*` | **Independent** of main `llm_base_url` unless you change policy. |
| **Computer use** | **`responses.create`** + built-in `computer` tool | `AsyncOpenAI` constructed **inside** `tools/computer_use.py` | N/A (uses `settings.openai_api_key`, OpenAI default base URL) | **OpenAI-specific**; not assumed on DashScope. |

\*The agent loop and executor use **`effective_decision_model()`** from `llm_client`, which returns the active provider’s model when `llm_provider` is set, otherwise `PolicyLLM.decision_model`.

Relevant code anchors:

- Shared client: `backend/llm_client.py` — default singleton plus routed clients; `effective_decision_model()`; `llm_provider_scope(request)`.
- JSON decision: `backend/decision.py` — `response_format={"type": "json_object"}`.
- Agent tools: `backend/agent_loop.py` — `tools=`, `tool_choice="auto"`, message append with `model_dump`.
- Computer use: `backend/tools/computer_use.py` — `oai.responses.create(...)`.

**Architecture note:** Decision → constraint → execute separation stays as today. Qwen is a **drop-in candidate** for the **same** Chat Completions calls, not a replacement for constraint logic or tool execution.

---

## 3. Straightforward Path (Minimal Integration)

**Concept:** Point the existing OpenAI SDK at DashScope’s **OpenAI-compatible Chat Completions** endpoint and set the model id to a Qwen 3.5 Plus variant (e.g. `qwen3.5-plus` or a dated snapshot from Alibaba’s doc).

1. **Region and base URL** — Pick the URL from Alibaba’s compatibility doc for your region (e.g. international often uses a `.../compatible-mode/v1` host). **Do not hardcode in Python**; set `llm_parameters.llm_base_url` in `policy.json` or a sparse profile (see §6).
2. **API key** — `get_client()` reads **`OPENAI_API_KEY`** via `settings.openai_api_key`. For a Qwen-only profile, that env var can hold the **DashScope API key** (same variable name, different secret). Document this clearly for operators so they do not mix keys across profiles.
3. **Model name** — Set `llm_parameters.decision_model.value` to the exact string from Alibaba’s model list for Qwen 3.5 Plus.
4. **Memory** — Leave `memory_base_url` null and keep `memory_model` on OpenAI if you want **apples-to-apples** tests on the main chat path only. Alternatively, point memory at DashScope only after JSON + long-context behavior is validated.

**Governance:** Per project rules, model names and base URLs belong in **`policy.json`** (or profile overlay), not in code.

---

## 4. Problem Spots (Validate, Don’t Assume)

These are the highest-risk mismatches when moving from OpenAI GPT‑5.x to Qwen on compatible Chat Completions.

### 4.1 JSON mode (`json_object`) — **Critical**

The decision layer requires a single JSON object in the assistant message. If DashScope ignores or weakly enforces `response_format={"type": "json_object"}`, you will see more `_parse_llm_json` recoveries or hard failures → fallback to `on_decision_error` in policy.

**Mitigation:** Soak-test decision calls; if needed, tighten prompts or add provider-specific handling only after measuring (avoid silent overrides of AI choices per architecture rules).

### 4.2 Tool calling shape — **High**

The agent loop expects standard **function tool calls** (`tool_calls`, `tool_call_id`, `role: "tool"`). Minor differences in parallel calls, empty arguments, or streaming tool deltas can break iterations.

**Mitigation:** Run real agent scenarios (web + filesystem + code tools) and watch `PipelineTrace` / logs.

### 4.3 Streaming — **Medium**

Executor uses streaming `chat.completions.create` in some paths. Providers vary in chunk shape and finish reason handling.

**Mitigation:** Test streaming UI paths; compare with non-streaming if issues appear.

### 4.4 Singleton client + one base URL — **Operational**

`get_client()` builds **one** global `AsyncOpenAI` instance. You cannot simultaneously target OpenAI and DashScope in the **same process** without either:

- process restart + profile switch, or  
- future code: per-request client or keyed clients (out of scope for this doc).

### 4.5 API key semantics — **Operational**

Main path uses one `openai_api_key`. **browser_use** and **computer_use** may still expect **OpenAI** credentials and endpoints. A “Qwen profile” does not automatically retarget those unless explicitly designed.

### 4.6 Computer use — **Out of scope for Qwen parity**

`computer_use.py` uses **`responses.create`** and OpenAI’s **`computer`** tool. Treat **computer.use** as **unsupported or OpenAI-only** until DashScope documents an equivalent primitive.

### 4.7 Parameters and extras

Some OpenAI parameters (reasoning effort, verbosity, certain beta flags) may be unsupported or mapped differently. Unknown parameters may be ignored or rejected depending on the gateway.

**Mitigation:** Start with **minimal** `create()` arguments (model, temperature, messages, and only what AP already sends).

---

## 5. Where Qwen / DashScope Can Be *Better* or *Different* (Exploration)

Use these as **optional phases**, not blockers for basic Chat Completions parity.

| Feature | What it is | Relation to AP today | Possible advantage |
|--------|------------|----------------------|--------------------|
| **Large context** | Qwen 3.5 Plus advertises very large context (see current Alibaba specs). | Helps long system prompts + long transcripts without extra RAG work. | Fewer “lost middle” issues on big repos / long chats — **measure** on real traces. |
| **Multilingual** | Strong non-English coverage in Qwen lineage. | Prompts are mostly English; users may not be. | Better UX for multilingual tasks without changing pipeline. |
| **Responses API + `code_interpreter`** | Managed Python sandbox on Alibaba’s side. | AP has **no** equivalent in the main loop; math/data is indirect via tools or model text. | Offload **isolated** numerical / CSV-style work without MCP — **new** capability, different trust boundary (vendor sandbox). |
| **Responses API + `web_search` / extractors** | Provider-hosted search/browse helpers. | AP uses **Exa MCP** and custom `web.search`. | Could reduce MCP dependency for some flows **or** duplicate/conflict with existing tools — needs explicit product decision. |
| **`previous_response_id`** (Responses) | Chained turns without resending full message array. | AP builds full `messages` each time. | Lower payload / simpler server-side state — **only** if you adopt Responses for a specific sub-flow. |
| **Cost** | Often lower $/token vs frontier OpenAI on comparable tiers. | Same tokenized prompts. | Cheaper soak tests and shadow traffic — verify quality first. |

**Recommendation:** Ship **Chat Completions parity** first; document Responses / built-in tools as **Phase B** experiments behind a flag or a small standalone script before wiring into `brain.py`.

---

## 6. Suggested Operational Layout (No Code Required to Understand)

- **Base policy:** Keep `policy.json` on OpenAI defaults for production.
- **Profile:** Add `policy.qwen.json` (sparse) overriding only:
  - `llm_parameters.llm_base_url`
  - `llm_parameters.decision_model`
  - Optionally `llm_parameters` temperatures if the provider recommends different ranges.
- **Env:** `AP_POLICY_PROFILE=qwen` and `OPENAI_API_KEY=<dashscope_key>` for that deployment or shell session.
- **UI (future):** Per-session “model tag” should map to **profile + env** or to **request-scoped overrides** once the backend supports them; until then, profile + restart (or separate process) is the honest model.

---

## 7. Validation Checklist (Before Calling It Done)

- [ ] Decision: JSON schema stable; no spike in `on_decision_error` fallbacks.
- [ ] Executor: Direct answers and tool-follow-up answers read normally (streaming OK).
- [ ] Agent loop: Multiple tools in one turn; blocked tool paths; final synthesis without tools.
- [ ] Planner / supervisor (if enabled): Plans decompose and complete without JSON glitches.
- [ ] Token accounting: `token_tracker` labels still make sense for cost dashboards.
- [ ] Explicitly try **computer.use** / **browser_use** on OpenAI credentials if those features must keep working while the main model is Qwen.

---

## 8. Summary

| Aspect | Verdict |
|--------|--------|
| **Same abilities as GPT‑5.4?** | **No** — different model; comparable *API surface* for Chat Completions + function tools if compatibility holds. |
| **Straightforward?** | **Yes in principle** — `llm_base_url` + model id + key; AP already uses `AsyncOpenAI` everywhere for the main path. |
| **Riskiest technical spots?** | **JSON decision mode**, **tool-calling round-trips**, **streaming**, **singleton client**, **computer use / Responses**. |
| **Worth exploring later?** | **Responses API**, **`code_interpreter`**, provider **web_search**, **context size**, **multilingual**, **cost** — as optional extensions, not silent replacements for MCP tools. |

This file is the integration map; concrete code and UI changes should reference it and stay aligned with `policy.json` and the decision → constraint → execute split.
