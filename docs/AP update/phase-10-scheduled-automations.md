# Phase 10 — Scheduled automations

Phase 10 builds on Phase 9 (Obsidian vault + AP tools). It adds **time-based triggers** so AP can run without a user message.

## Goals

- Run defined jobs on a schedule (daily briefing, weekly scrape, etc.).
- Write outputs into the Obsidian vault (daily notes, project folders) using the same markdown conventions as Phase 9.
- Keep a clear boundary: **Phase 9 = on-demand chat + vault tools**; **Phase 10 = scheduler + unattended execution**.

## Non-goals (for initial Phase 10)

- Full email/calendar product integrations (separate auth and APIs).
- Obsidian running headless for notifications (Reminder plugin still assumes Obsidian when applicable).
- Replacing the decision/constraint/execute pipeline with a different agent framework.

## Architecture sketch

```mermaid
flowchart LR
  Scheduler[Scheduler_process]
  AP[AP_backend]
  Vault[Obsidian_vault]
  Scheduler -->|"HTTP_or_internal_call"| AP
  AP --> Vault
```

- **Scheduler:** systemd timer, cron, or APScheduler in a small sidecar process. Wakes at configured times.
- **Invocation:** POST to a dedicated endpoint (e.g. `/automations/run`) with `automation_id` and a server-side secret, **or** internal Python entrypoint if scheduler lives in the same repo.
- **Session:** Use a fixed `session_id` per automation (e.g. `automation-morning-briefing`) so logs and memory stay isolated from human chat.
- **Grants:** Obsidian writes require session grant in normal chat. For automations, either:
  - **Option A:** Bypass session grant when `request.metadata.automation === true` and policy allows listed automation IDs (governance in `policy.json`), or
  - **Option B:** Pre-call `grant_obsidian_session` for the automation session at process start (simpler, same in-memory caveats as chat).

## Automation definitions

Store in the vault under `/System/Automations/` (one YAML or Markdown file per job) **or** in `policy.json` under an `automations` key. Each entry should include:

| Field | Purpose |
|--------|---------|
| `id` | Stable identifier |
| `schedule` | Cron expression or human-readable rule resolved by scheduler |
| `prompt` / `task` | Text passed as user input to the pipeline |
| `allowed_capabilities` | Optional allowlist; default = follow normal decision layer |
| `output_hint` | Where to write (e.g. append to today daily note section) |

## Example automations (from Phase 9 doc)

| Job | Schedule | Example tools | Output target |
|-----|----------|---------------|---------------|
| Morning briefing | 07:00 daily | `web.search`, optional `browser.extract` | `Daily/YYYY-MM-DD.md` → Notes or AP section |
| BCBID opportunities | Monday 09:00 | `browser.extract` | `/Projects/Nordsr/` markdown |
| Favorites / YouTube | On demand or daily | `browser.act` / extract | `/Notes/Favorites/` |

## Security

- Automations that write to disk or call external APIs must be **authenticated** at the HTTP boundary (shared secret, localhost-only, or mTLS).
- Do not expose `/automations/run` on the public internet without hardening.

## Deliverables (implementation order)

1. This design doc (done).
2. `policy.json` section `automations` (provisional) with `enabled`, `definitions[]`, and `internal_secret` env reference.
3. FastAPI route `POST /automations/run` (or internal only) that builds a `TaskRequest` and calls `brain.process`.
4. Scheduler unit (repo script or systemd) documented in README or ops notes.
5. One pilot automation (e.g. append a single line to today’s daily note) to validate end-to-end.

## References

- [phase-9-obsidian-integration.md](./phase-9-obsidian-integration.md) — vault layout, plugins, Phase 9d UI.
- [future-features.md](../future-features.md) — backlog alignment.
