## AP OS Memory State

### Core Architecture & Pipeline
*   **Pipeline:** Understand → Decide → Constrain → Execute → Remember.
*   **Constraint Layer:** Must remain pure Python (no LLM usage).
*   **Agent Loop Optimization:** Implement mid-loop compression to prevent token usage explosion. Strategy: Compress older tool results in-place after each iteration, retaining the last few results at full size.

### Tooling & Constraints
*   **Executor Preference:** Qwen 3.6 Plus is preferred for cost efficiency on the executor; the decision layer utilizes native tool calling.
*   **Data Modeling:** For V1, avoid Neo4j. Use JSON artifacts derived from tree-sitter analysis combined with local LLMs.
*   **Token Limits:** `cost_tracking.max_tokens_per_request` has been raised to `200000` for long agent runs.
*   **Code Reading Fallback:** In `mcp_treesitter.py`, the `code.read` fallback mechanism must attempt `filesystem.read` if `get_file` fails (logging a warning first).

### Future Tasks & Plans
*   **Phase 13 (Code Intelligence):** Plan involves creating an indexer, using Gemma for summaries, and building a prompt builder.
*   **Memory Location:** Live repository overview files are targeted for storage under `~/.ap/memory/code/`.
*   **Scope Constraint:** Sourcegraph integration is explicitly out of scope for the current repository size.
