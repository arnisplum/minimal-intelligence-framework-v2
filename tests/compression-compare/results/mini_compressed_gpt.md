## Prior memory

- User is building **AP OS**: pipeline is understand → decide → constrain → execute → remember.
- **Constraint layer** must stay pure Python (no LLM).
- User prefers **Qwen 3.6 Plus** for cost on executor; decision layer uses native tool calling.

## Updated project memory

- Add **mid-loop compression** in the agent loop so token usage does not explode; compress older tool results in-place after each iteration while keeping the last few at full size.
- `cost_tracking.max_tokens_per_request` is now **200000** for long agent runs.
- For `code.read`, the **treesitter fallback** should try `filesystem.read` if `get_file` fails.
- **Phase 13** is code intelligence:
  - live repo overview files under `~/.ap/memory/code/` eventually
  - planned pieces: indexer + Gemma for summaries + prompt builder
  - **no Sourcegraph** for this repo size
- **Do not use Neo4j for v1**; use **JSON artifacts** from tree-sitter + local LLM instead.
