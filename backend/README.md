# AP Personal AI Backend — v0.1

An AI-first decision backend where semantic understanding drives action.

## Core Formula

```
Output = Execute( Constrain( Decision(M, T, W, G), R, P, A ) )
```

| Symbol | Meaning |
|--------|---------|
| M | Memory — relevant context |
| T | Task — what the user wants done |
| W | Why — purpose / motivation |
| G | Goal — definition of done |
| R | Rules — system constraints |
| P | Permissions — approval requirements |
| A | Available — tools / capabilities |

## Pipeline

```
understand → decide → constrain → execute
```

Every request flows through three cleanly separated layers:

1. **Decision** (`decision.py`) — The AI brain. Semantically evaluates M, T, W, G
   and determines the ideal action. No keyword matching.
2. **Constraint** (`constraint.py`) — The control surface. Applies rules, permissions,
   and safety limits. Never re-decides, only shapes.
3. **Execution** (`executor.py`) — Performs the approved action. Does not guess or
   reinterpret intent.

## Project Structure

```
backend/
  main.py              ← FastAPI entry point
  brain.py             ← Orchestrator: wires the pipeline
  decision.py          ← Decision layer (LLM semantic evaluation)
  constraint.py        ← Constraint layer (rules + permissions)
  executor.py          ← Execution layer
  rules.py             ← System boundary definitions (R, P, A)
  schemas.py           ← All structured intermediate objects
  memory.py            ← Memory manager
  tool_router.py       ← Capability → tool resolution
  tool_executor.py     ← Tool execution with retries
  config.py            ← Settings from .env
  tool_registry.json   ← Declarative tool metadata
  tools/
    web_search.py      ← web.search capability
    calculator.py      ← math.calculate capability
    file_reader.py     ← filesystem.read capability
  memory/
    global_memory.md   ← Cross-project stable context
    project_memory.md  ← Project-specific context
    task_frame.md      ← Current task (ephemeral)
```

## Quick Start

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
# Optional: DASHSCOPE_API_KEY when using llm_provider=qwen (see policy.json → llm_providers)

uvicorn main:app --reload
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/process` | Full pipeline — returns complete `PipelineTrace` |
| POST | `/ask` | Simple — returns only `ExecutionResult` |
| GET | `/health` | Liveness check |
| GET | `/capabilities` | List available capability families |

### Example Request

```bash
curl -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{"user_input": "What is 3 + 4?"}'
```

### Example Response (abbreviated)

```json
{
  "decision": {
    "mode": "direct",
    "intent_summary": "The user wants to compute 3 + 4",
    "direct_answer": "7",
    "confidence": 0.99
  },
  "constraint": {
    "allowed": true,
    "final_mode": "direct",
    "reason": "No constraints needed"
  },
  "execution": {
    "success": true,
    "output": "7",
    "mode_used": "direct"
  }
}
```

## Architecture Principles

- **Semantic, not keyword** — The Decision layer uses LLM evaluation, not keyword lists
- **Inspectable** — Every intermediate object is serialisable and loggable
- **Separated concerns** — Decision, Constraint, and Execution never collapse
- **Capability-based tools** — AI thinks in capabilities, router resolves to scripts
- **Safe autonomy** — AI decides, backend constrains, executor performs
