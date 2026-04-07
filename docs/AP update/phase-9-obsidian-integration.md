# Phase 9 — AP + Obsidian Integration

## Vision

AP becomes a personal operating system. Obsidian is the knowledge layer —
tasks, notes, lists, ideas, favorites, project plans all live there as
markdown. AP is the intelligence layer — it reads, writes, generates,
routes, and reasons about everything in the vault.

```
You ←→ AP (brain) ←→ Obsidian Vault (knowledge store)
                  ←→ Web / Browser (external data)
                  ←→ Filesystem (project files)
                  ←→ Calendar API (future — time layer)
                  ←→ Email API (future — communication layer)
                  ←→ Scheduler (future — automation layer)
```

Obsidian stays independent — you can open it, browse, edit manually.
AP connects through a tool module that does direct file I/O.
No MCP server, no REST API, no external dependencies.

---

## Vault Setup

**Path:** `/home/arnis/Documents/AP Organizer/AP Organizer/`

```
AP Organizer/
├── Daily/                    ← daily notes (YYYY-MM-DD.md)
├── Tasks/                    ← recurring tasks, project task lists
│   └── Recurring.md          ← all recurring tasks live here
├── Inbox/                    ← quick capture (ideas + reminders)
├── Notes/
│   ├── Shopping/             ← rolling lists (Costco.md, etc.)
│   ├── Favorites/            ← collections (Music.md, Tools.md, etc.)
│   └── Ideas/                ← brainstorms, project concepts
├── Projects/                 ← project references, boards, plans
├── Calendar/                 ← (future: weekly/monthly reviews)
├── System/
│   ├── Dashboard.md          ← READ ONLY — Tasks plugin queries
│   └── Workspaces.md         ← AP's map of your world
├── Templates/
│   └── Daily Template.md     ← READ ONLY — structure only
└── .obsidian/                ← NEVER TOUCH — plugin config
```

Vault path lives in `policy.json`, never hardcoded in Python.

---

## Obsidian Plugin Stack

### Currently installed

| Plugin | Purpose | Status |
|--------|---------|--------|
| obsidian-tasks-plugin | Task management, dates, recurrence, priorities | Installed, working |
| obsidian-reminder-plugin | Timed notifications via `(@date time)` syntax | Installed, working — sends Ubuntu desktop notifications with `useSystemNotification: true` |
| dataview | Metadata queries, required by Day Planner | Installed, working |
| calendar | Date picker sidebar for daily notes | Installed, working |

### Need to install

| Plugin | Purpose | Why |
|--------|---------|-----|
| **Full Calendar Remastered** (v0.12.7+) | Real calendar with day/week/month views, time slots, drag-and-drop | Solves time-based scheduling. Integrates directly with Tasks plugin — your tasks show on the calendar. Supports Google Calendar two-way sync, CalDAV. |
| **Day Planner** (v0.28.0+) | Timeline sidebar, time blocking, multi-day planner view | Visual timeline of your day. Reads time-blocked tasks from daily notes. Mini-timeline in status bar shows next 3 hours. Requires Dataview (already installed). |
| **Obsidian Kanban** (optional) | Markdown-backed Kanban boards | Project management boards (e.g., Nordsr construction pipeline). Each board is a .md file AP can read/write. |

### Plugin installation steps (manual — do once)

1. Open Obsidian → Settings → Community plugins → Browse
2. Search "Full Calendar Remastered" → Install → Enable
3. In Full Calendar settings → Calendars → New Calendar → select "Tasks" type
4. Search "Day Planner" → Install → Enable
5. (Optional) Search "Kanban" → Install → Enable

---

## Task Syntax — Complete Reference

### Tasks plugin emoji (dates, priority, recurrence)

The Tasks plugin reads task lines **backwards from the end**. As soon as it
hits something it doesn't recognize, it stops parsing.

**Dates (YYYY-MM-DD only — no times, not configurable):**

| Emoji | Purpose | Example |
|-------|---------|---------|
| `📅`  | Due date — deadline | `📅 2026-04-06` |
| `⏳`  | Scheduled date — when you plan to work on it | `⏳ 2026-04-05` |
| `🛫`  | Start date — when the task becomes actionable | `🛫 2026-04-04` |
| `➕`  | Created date (auto-added if enabled in settings) | `➕ 2026-04-04` |
| `✅`  | Done date (auto-appended when task completed) | `✅ 2026-04-06` |
| `❌`  | Cancelled date (auto-appended when task cancelled) | `❌ 2026-04-06` |

**Priority:**

| Emoji | Level |
|-------|-------|
| `🔺`  | Highest |
| `⏫`  | High |
| `🔼`  | Medium |
| (none) | Normal |
| `🔽`  | Low |
| `⏬`  | Lowest |

**Recurrence** — `🔁` + natural language. Must have at least one date.

```
🔁 every day                        🔁 every month on the 1st
🔁 every weekday                    🔁 every month on the last
🔁 every week on Sunday             🔁 every 3 months
🔁 every week on Tuesday, Friday    🔁 every year
🔁 every 2 weeks                    🔁 every 2 weeks when done
```

**Statuses:**

| Markdown | Meaning |
|----------|---------|
| `- [ ]`  | TODO |
| `- [x]`  | Done |
| `- [-]`  | Cancelled |
| `- [/]`  | In Progress |

### Time blocks (Full Calendar Remastered)

Time blocks go **in the task description** using parentheses:

| Format | Example | Result on calendar |
|--------|---------|-------------------|
| Single time (24h) | `(14:30)` | Event at 2:30 PM |
| Time range (24h) | `(9:00-10:30)` | Event from 9-10:30 AM |
| Single time (12h) | `(2:30 PM)` | Event at 2:30 PM |
| Time range (12h) | `(9:00 AM-10:30 AM)` | 9-10:30 AM |

When you drag a task to a time slot on the calendar, Full Calendar
writes the time block back into the markdown automatically.

### Timed reminders (Reminder plugin)

Reminder notifications use `(@YYYY-MM-DD HH:mm)` syntax.
Goes inside the description, before emoji metadata. Triggers a
Ubuntu desktop notification at the specified time.

### Complete field order on a task line

```
- [ ] Description (time-block) (@reminder) priority recurrence start scheduled due #tags
```

### Full examples

```markdown
# Simple task — due date only
- [ ] Check emails 📅 2026-04-06 #AP

# Task with time block on calendar + due date
- [ ] Gym (18:00-19:00) 📅 2026-04-06 #Arnis

# Task with time block + reminder notification 15 min before
- [ ] Board meeting (10:00-11:00) (@2026-04-06 09:45) 📅 2026-04-06 #AP

# Task with priority
- [ ] Fix critical bug 🔺 📅 2026-04-06 #AP

# Task with start + due (available window)
- [ ] Prepare report 🛫 2026-04-05 📅 2026-04-08 #AP

# Recurring task (lives in /Tasks/Recurring.md, NOT in daily notes)
- [ ] Gym (18:00-19:00) 🔁 every day 📅 2026-04-06 #Arnis
- [ ] Check emails 🔁 every weekday 📅 2026-04-07 #AP
- [ ] Weekly review 🔁 every week on Sunday 📅 2026-04-13 #Arnis
```

### Critical rules AP must follow

1. **Dates are YYYY-MM-DD only.** No times in date fields. No `📅 tomorrow`.
2. **Tasks reads backwards.** Tags and block links can follow emojis.
   Any other text after emojis breaks parsing.
3. **Recurring tasks NEVER go in Daily Notes.** Recurring + daily = duplicates.
   Recurring tasks live in `/Tasks/Recurring.md`.
4. **Single-line only.** No multi-line tasks.
5. **Never write into `Templates/`.** Structure only.
6. **Never write into `System/Dashboard.md`.** Query blocks only.
7. **Never touch `.obsidian/`.** Plugin config.
8. **Time blocks go in parentheses in the description.** `(18:00-19:00)`
   Not in date emojis.

---

## Content Types AP Manages

### 1. Daily Tasks

Date-bound. Live in `/Daily/YYYY-MM-DD.md` under the correct section.

```
"Gym tomorrow at 18:00" → /Daily/2026-04-06.md → ## 🧍 Arnis
```

### 2. Recurring Tasks

Repeat on schedule. Live in `/Tasks/Recurring.md`. The Tasks plugin
handles creating new instances when you complete one.

```
"Gym every day at 18:00" → /Tasks/Recurring.md
```

### 3. Rolling Lists (shopping, packing, etc.)

Dateless. Items pile up over time, get checked off when done.
Each list is a file in `/Notes/Shopping/`.

```
"Add eggs to Costco list" → /Notes/Shopping/Costco.md
```

```markdown
# Costco

- [ ] Eggs
- [ ] Protein bars
- [ ] Paper towels
```

Items checked off are either removed or moved to a `## Purchased` section.

### 4. Quick Capture + Reminder

Walking, have an idea, tell AP. It lands in `/Inbox/` with an optional
reminder so you don't forget.

```
"Note this idea, remind me Tuesday" → /Inbox/2026-04-05 - Idea.md
```

```markdown
# Idea: Better memory compression
(@2026-04-08)

What if we compress memories by topic clusters instead of chronologically?
```

The `(@2026-04-08)` triggers a Reminder notification on Tuesday.

### 5. Personal Favorites / Collections

Curated lists that grow over time. Live in `/Notes/Favorites/`.

```
"Save this as my favorite morning music" → /Notes/Favorites/Morning Music.md
```

```markdown
# Morning Music

- [Chill House Mix](https://youtube.com/...) — great for coding
- [Lo-fi Jazz](https://youtube.com/...) — morning coffee vibe
```

### 6. Linked-File Tasks (tasks that point to detail docs)

Tasks can link to detail files via `[[wiki-links]]`. The task is the
pointer, the linked file has the full content.

```markdown
# In a daily note or task list:
- [ ] Shopping 📅 2026-04-06 [[Shopping/Costco]] #Arnis
- [ ] New software idea [[Ideas/App Concept]] #AP
- [ ] Nordsr bid pipeline [[Projects/Nordsr/bid-pipeline]] #AP
```

Clicking the link in Obsidian opens the detail file. AP can read both
the task and the linked file to understand the full context.

### 7. Notes & Brainstorms

Longer content. Lives in `/Notes/Ideas/` or appended to daily note
`## 📝 Notes` section.

```
"Let's brainstorm about X" → conversation → "write these down"
→ /Notes/Ideas/X Brainstorm.md or /Daily/today → ## 📝 Notes
```

### Decision layer routing

| User says | Content type | Capability |
|-----------|-------------|------------|
| "Gym tomorrow at 18:00" | Daily task | `obsidian.add_task` |
| "Gym every day" | Recurring | `obsidian.add_recurring` |
| "Add eggs to Costco" | List item | `obsidian.list_add` |
| "What do I need from Costco?" | List read | `obsidian.list_read` |
| "Got the eggs" (at Costco) | List check | `obsidian.list_check` |
| "Note this idea, remind Tuesday" | Quick capture | `obsidian.quick_capture` |
| "Save this as favorite music" | Favorite | `obsidian.save_favorite` |
| "Show my tasks today" | Task read | `obsidian.read_tasks` |
| "Mark gym as done" | Task complete | `obsidian.complete_task` |
| "Write these ideas down" | Note | `obsidian.add_note` |
| "Show the Nordsr bid pipeline doc" | File read | `filesystem.read` (not Obsidian) |

The decision layer routes semantically. "Add eggs to Costco" is clearly
a list operation, not a scheduled task. No keyword matching needed.

---

## Workspace Map

For AP to route intelligently between Obsidian, filesystem, and web,
it needs a map of what lives where. This lives in the vault at
`/System/Workspaces.md`:

```markdown
# AP Workspace Map

## Personal (Obsidian vault)
- Daily tasks → /Daily/
- Recurring habits → /Tasks/Recurring.md
- Shopping lists → /Notes/Shopping/
- Ideas & quick capture → /Inbox/
- Favorites → /Notes/Favorites/
- Brainstorms → /Notes/Ideas/

## Projects
- AP (this project) → /home/arnis/Documents/Minimal Intelligence Framework v2/
- Nordsr Construction → /home/arnis/Documents/Nordsr/
  - Bid pipeline → bid-pipeline.md
  - Data retrieval → data-retrieval.md

## External Sources
- BCBID listings → https://bcbid.gov.bc.ca (browser.extract)
- General research → web.search
```

AP reads this at startup or on first vault access. When you say
"show the BCBID bid pipeline doc," AP knows: that's in Nordsr's
project folder, use `filesystem.read`.

---

## Permission Model — Session Grant (Option C)

### How it works

1. First `obsidian.*` write in a conversation triggers inline confirm:
   ```
   AP: "Adding to tomorrow's tasks: Gym (18:00-19:00) — ok?"
   User: "yes"
   ```
2. AP remembers: this session has vault-write permission.
3. All subsequent `obsidian.*` writes in that session auto-approve:
   ```
   User: "Also add buy groceries and call dentist"
   AP: "Added both to tomorrow. 3 tasks total now."
   ```
4. Session ends → permission resets. Next conversation starts fresh.

### Implementation

- New `ApprovalLevel.SESSION_GRANT` in `schemas.py`
- Constraint returns `SESSION_GRANT` for `obsidian.*` writes
- Executor checks session state: if first write → confirm. If already
  granted → execute and inform after.
- Session grant stored in request context, not persisted to disk.
- Read capabilities (`obsidian.read_*`, `obsidian.list_*`, `obsidian.search`)
  always allowed — no confirmation needed.

### Policy config

```json
"session_grant": {
  "value": [
    "obsidian.add_task",
    "obsidian.add_recurring",
    "obsidian.add_note",
    "obsidian.quick_capture",
    "obsidian.save_favorite",
    "obsidian.list_add",
    "obsidian.list_check",
    "obsidian.list_create",
    "obsidian.complete_task",
    "obsidian.cancel_task",
    "obsidian.move_task",
    "obsidian.ensure_daily"
  ],
  "reason": "Obsidian writes are low-risk, scoped to personal vault. First write asks, rest of session auto-approved."
}
```

---

## Full Capability Map

### Read capabilities (always allowed, no confirmation)

| Capability | Primary arg | What it does |
|---|---|---|
| `obsidian.read_tasks` | `filter` | Read tasks filtered by date/tag/status |
| `obsidian.read_file` | `path` | Read any vault file |
| `obsidian.list_folder` | `folder` | List files in a vault folder |
| `obsidian.search` | `query` | Full-text search across vault |
| `obsidian.list_read` | `list_name` | Read a named list (e.g., "Costco") |

### Write capabilities (session grant — first asks, rest auto)

| Capability | Primary arg | What it does |
|---|---|---|
| `obsidian.add_task` | `task` | Add task to daily note under correct section |
| `obsidian.add_recurring` | `task` | Add recurring task to `/Tasks/Recurring.md` |
| `obsidian.complete_task` | `task` | Mark `[x]`, append `✅ YYYY-MM-DD` |
| `obsidian.cancel_task` | `task` | Mark `[-]`, append `❌ YYYY-MM-DD` |
| `obsidian.move_task` | `task` | Move task between dates/sections |
| `obsidian.add_note` | `content` | Append to daily note `## 📝 Notes` section |
| `obsidian.quick_capture` | `content` | Idea + optional reminder to `/Inbox/` |
| `obsidian.save_favorite` | `content` | Add to a favorites collection |
| `obsidian.list_add` | `item` | Add item(s) to a named list |
| `obsidian.list_check` | `item` | Check off / remove items from a list |
| `obsidian.list_create` | `list_name` | Create a new list (AP can populate) |
| `obsidian.ensure_daily` | `date` | Create daily note from template if missing |

---

## Daily Note Template

Current template at `Templates/Daily Template.md`:

```markdown
# Daily Briefing — {{date}}

---

## 🔁 Carry Over Tasks
` ` `tasks
not done
path includes Daily
happens before today
group by filename
sort by due
` ` `

---

## 🧍 Arnis
- [ ]

## 🤖 AP
- [ ]

---

## 🎯 Top 3 Today
- [ ]

---

## 📝 Notes
-

---

## ✅ Done Today
-
```

AP creates daily notes by copying this template and replacing `{{date}}`
with `YYYY-MM-DD`. The carry-over section is a Tasks query block — AP
writes nothing there, the plugin renders it live.

---

## AP-Side Implementation

### Code structure

```
backend/tools/obsidian/
├── __init__.py          ← re-exports registered tools, loads vault config
├── tasks.py             ← add_task, add_recurring, complete, cancel, move, read_tasks
├── lists.py             ← list_add, list_read, list_check, list_create
├── notes.py             ← add_note, quick_capture, save_favorite
├── vault.py             ← read_file, list_folder, search, ensure_daily
└── formatting.py        ← _format_task, _parse_tasks, _find_section, _insert_in_section
```

`pkgutil.iter_modules` in `main.py` already auto-imports subpackages —
the `__init__.py` just needs to import the submodules so decorators fire.

### Pipeline changes

| File | Change |
|------|--------|
| `schemas.py` | Add `SESSION_GRANT` to `ApprovalLevel` enum |
| `constraint.py` | Handle `session_grant` permission tier — return `SESSION_GRANT` for listed capabilities without requiring Agent Mode |
| `executor.py` | Handle `SESSION_GRANT` approval — check session state, confirm on first write, auto-approve subsequent |
| `policy.json` | Add `obsidian` config section, `session_grant` permission list, `obsidian.*` capabilities |
| `tool_registry.json` | Add entries for all 17 capabilities with parameter schemas |
| `decision_system.md` | Add Obsidian capabilities section with routing guide and tool_args examples |
| `policy_loader.py` | Load `obsidian` config section, expose vault path and folder mappings |

### AP Frontend — Obsidian data views

The AP frontend can show vault data in dedicated panels:

| View | What it shows | Data source |
|------|---------------|-------------|
| **Today panel** | Today's tasks grouped by section, progress bar | `obsidian.read_tasks` filter=today |
| **Calendar view** | Embedded calendar or link to Full Calendar | Read from `/Daily/` + recurring tasks |
| **Lists panel** | Shopping lists, checklists with check/uncheck | `obsidian.list_read` |
| **Inbox** | Quick captures with reminder status | Read `/Inbox/` folder |

These are read-only views in the AP UI. Editing still goes through
the chat interface (tell AP what to change) or directly in Obsidian.
The frontend calls the same `obsidian.*` capabilities the chat uses.

---

## Implementation Phases

### Phase 9a — Core vault operations

**Obsidian side:**
- [ ] Install Full Calendar Remastered plugin
- [ ] Configure Full Calendar: add Tasks calendar source
- [ ] Install Day Planner plugin
- [x] Create missing vault folders: `/Notes/Shopping/`, `/Notes/Favorites/`,
      `/Notes/Ideas/`, `/Projects/`, `/System/Workspaces.md`
- [ ] (Optional) Install Obsidian Kanban plugin

**AP side:**
- [x] Create `backend/tools/obsidian/` package (5 files)
- [x] Implement task capabilities: `add_task`, `add_recurring`, `read_tasks`,
      `complete_task`, `cancel_task`, `move_task`
- [x] Implement vault operations: `read_file`, `list_folder`, `ensure_daily`, `search`
- [x] Add entries to `tool_registry.json`
- [x] Add `obsidian` config section to `policy.json`
- [x] Add `obsidian.*` to `capabilities` in `policy.json`
- [x] Update `decision_system.md` with Obsidian capabilities
- [ ] Test: "Add gym tomorrow at 18:00" → correct markdown in vault

### Phase 9b — Lists, capture, favorites

**AP side:**
- [x] Implement list capabilities: `list_add`, `list_read`, `list_check`,
      `list_create`
- [x] Implement note capabilities: `add_note`, `quick_capture`, `save_favorite`
- [x] Implement `search` capability (full-text across vault)
- [x] Implement `move_task` capability
- [ ] Test: "Add eggs to Costco list" → correct file in vault
- [ ] Test: "Note this idea, remind Tuesday" → Inbox file with reminder

### Phase 9c — Permission model + workspace map

**AP side:**
- [x] Add `SESSION_GRANT` to `ApprovalLevel` in `schemas.py`
- [x] Update `constraint.py` to handle `session_grant` tier
- [x] Update `executor.py` for session-grant confirm flow
- [x] Add `session_grant` list to `policy.json`
- [x] Create `/System/Workspaces.md` in vault
- [x] Inject workspace map into retrieval static context (`memory/retrieval/retriever.py`, `PolicyObsidian.vault_path`)
- [x] Frontend: `POST /obsidian/grant-session`, **Allow Obsidian writes this session** + re-run last user message (`useChat`, `Message`, `api.ts`)
- [ ] Test: first write asks, subsequent writes auto-approve (manual chat E2E)
- **Note:** Session grants are stored **in process memory** on the API server; restart clears them.

### Phase 9d — Frontend views (optional, enhances UX)

**AP frontend side:**
- [x] Today panel: show today's tasks from vault (`GET /obsidian/today`, Vault tab)
- [x] Lists panel: load shopping list by name (`GET /obsidian/lists/{name}`) — read-only; edit via chat or Obsidian
- [x] Inbox panel: list inbox `.md` files (`GET /obsidian/inbox`)
- [ ] Calendar link or embedded view pointing to vault data

---

## Use Case Walkthroughs

### "Schedule gym every day at 18:00"

```
Decision: mode=tool, capability=obsidian.add_recurring
          tool_args={"task": "Gym", "recurrence": "every day",
                     "time": "18:00", "tag": "Arnis"}
Constraint: allowed=true, approval=SESSION_GRANT (first write → ask)
Executor: "Adding recurring task:
          - [ ] Gym (18:00-19:00) 🔁 every day 📅 2026-04-04 #Arnis — ok?"
User: "yes" → session granted
Tool: writes to /Tasks/Recurring.md
```

### "Add eggs and milk to Costco, paper towels too"

```
Decision: mode=tool, capability=obsidian.list_add
          tool_args={"list_name": "Costco",
                     "items": ["Eggs", "Milk", "Paper towels"]}
Constraint: allowed=true, approval=SESSION_GRANT (already granted)
Tool: appends to /Notes/Shopping/Costco.md
AP: "Added 3 items to Costco list (7 total now)"
```

### "What do I need from Costco?"

```
Decision: mode=tool, capability=obsidian.list_read
          tool_args={"list_name": "Costco"}
Constraint: allowed=true, approval=NONE (read)
Tool: reads /Notes/Shopping/Costco.md, returns items
AP: "Your Costco list has 7 items: Eggs, Milk, Paper towels, ..."
```

### "Got the eggs and milk" (at the store)

```
Decision: mode=tool, capability=obsidian.list_check
          tool_args={"list_name": "Costco", "items": ["Eggs", "Milk"]}
Tool: removes checked items from Costco.md
AP: "Checked off. 5 items remaining."
```

### "Note this: we should try topic-based memory compression. Remind Tuesday"

```
Decision: mode=tool, capability=obsidian.quick_capture
          tool_args={"content": "Try topic-based memory compression
                     instead of chronological",
                     "reminder": "2026-04-08"}
Tool: creates /Inbox/2026-04-05 - Topic-based memory compression.md
      with (@2026-04-08) reminder syntax
AP: "Noted. Reminder set for Tuesday."
```

### "Save this as my favorite morning music" (after sharing a YouTube link)

```
Decision: mode=tool, capability=obsidian.save_favorite
          tool_args={"collection": "Morning Music",
                     "content": "Chill House Mix — https://youtube.com/..."}
Tool: appends to /Notes/Favorites/Morning Music.md
AP: "Saved to your morning music collection."
```

### "Show the Nordsr bid pipeline doc so we can edit"

```
Decision: checks workspace map → Nordsr at /home/arnis/Documents/Nordsr/
          mode=tool, capability=filesystem.read
          tool_args={"path": "/home/arnis/Documents/Nordsr/bid-pipeline.md"}
Tool: reads file from filesystem (NOT Obsidian — different location)
AP: shows content, enters editing conversation
```

---

## Obsidian-Side Setup Checklist

Things to do in Obsidian before AP integration works:

- [ ] Install **Full Calendar Remastered** from Community Plugins
- [ ] In Full Calendar settings → add "Tasks" calendar source
- [ ] Install **Day Planner** from Community Plugins
- [ ] (Optional) Install **Obsidian Kanban** from Community Plugins
- [ ] Create folder: `/Notes/Shopping/`
- [ ] Create folder: `/Notes/Favorites/`
- [ ] Create folder: `/Notes/Ideas/`
- [ ] Create folder: `/Projects/`
- [ ] Create file: `/Tasks/Recurring.md` (header only)
- [ ] Create file: `/System/Workspaces.md` (AP workspace map)
- [ ] Verify Reminder plugin sends desktop notifications (already confirmed)
- [ ] Verify Tasks plugin recognizes tasks with time blocks `(HH:MM-HH:MM)`

---

## What NOT to Build in Phase 9

- **Email integration** — separate tool, separate auth, separate project
- **Contacts management** — separate tool
- **Scheduled automations** (morning briefing, BCBID scraping) — Phase 10,
  needs a scheduler service that triggers AP on a timer
- **Obsidian REST API** — direct file I/O is sufficient
- **MCP server wrapper** — keep it in-house, extract later if needed
- **Weekly review generation** — future feature on top of Phase 9
- **Analytics / time tracking** — out of scope
- **Priority auto-assignment** — AP should ask, not guess

---

## Future: Phase 10 — Scheduled Automations

Builds on Phase 9. AP runs tasks on a schedule without user initiation.

| Automation | Schedule | Tools used | Output |
|------------|----------|------------|--------|
| Morning briefing | Every day 07:00 | web.search, browser.extract | → Daily note `## 📝 Notes` |
| Email summary | Every day 08:00 | email API (future) | → Daily note `## 🤖 AP` |
| BCBID scraping | Every Monday 09:00 | browser.extract | → `/Projects/Nordsr/` |
| YouTube recommendations | On demand or daily | browser.extract | → `/Notes/Favorites/` |

Needs: Python scheduler (APScheduler or systemd timer), unattended AP execution,
automation definitions in `/System/Automations/`. Separate design doc.

---

## Resolved Design Decisions

| Question | Decision | Reason |
|----------|----------|--------|
| Permission model | **C: Session grant** | First write asks, rest auto. Natural, not annoying. |
| Code location | **`tools/obsidian/` folder** in AP backend | Clean, testable, one folder. Extract to MCP later if needed. |
| Time syntax | **`(HH:MM-HH:MM)`** in description | Full Calendar Remastered format. Compatible with Tasks plugin. |
| Reminder syntax | **`(@YYYY-MM-DD HH:mm)`** in description | Reminder plugin format. Triggers Ubuntu notifications. |
| Recurring task location | **`/Tasks/Recurring.md`** | Tasks plugin warns: never put recurring in daily notes. |
| Shopping lists | **One file per store** in `/Notes/Shopping/` | Clean, browsable in Obsidian. Items come and go. |
| Quick capture | **File per capture** in `/Inbox/` | Matches Obsidian conventions. Title = searchable. |
| Favorites | **One file per collection** in `/Notes/Favorites/` | Morning Music.md, Tools.md, etc. Append-only. |
| Linked-file tasks | **`[[wiki-links]]`** in task description | Native Obsidian feature. Task = pointer, file = detail. |
| Workspace map | **`/System/Workspaces.md`** | AP reads at startup to route between vault/filesystem/web. |
| Calendar | **Full Calendar Remastered** plugin | Real calendar UI with Tasks integration and time slots. |
| Timeline | **Day Planner** plugin | Sidebar timeline, time blocking, multi-day view. |
| Daily note creation | **Auto-create from template** | When AP writes to a date that doesn't have a note yet. |
| Is Obsidian the right tool? | **Yes** | Best for linked-file knowledge. Calendar/time solved by plugins. Only real gap is scheduled automation — that's AP's job (Phase 10). |
