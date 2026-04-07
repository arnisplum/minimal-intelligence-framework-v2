# Long-term memory

## AP philosophy / kernel
- Core formula started as: `Output = Execute(Decision(M_relevant, T_clear, W, D))`
- Current direction is a **recursive, purpose-driven execution loop** rather than a single-pass decision rule.
- Stronger framing: **gap-closing intelligence**:
  - “Given what I now know, what is the next best move that closes the gap between current reality and done-state, while staying aligned with purpose?”
- Explicit gap concept:
  - `G = EvaluateGap(M_relevant, W, D)`
  - loop continues while `G > threshold`
- Current loop shape:
  - read current memory/state
  - include any new user input
  - re-evaluate gap to done
  - generate next best task
  - execute
  - update memory
  - repeat until done

## Live memory steering / open-loop externally, closed-loop internally
- Important design principle: **open-loop to user, closed-loop internally**
  - internally: disciplined and recursive
  - externally: interruptible and collaborative
- User input should not be treated as a disruption; it becomes **live steering input** and is merged into memory/state.
- Memory is not just:
  - past conversation
  - retrieved documents
  - tool outputs
- Memory also includes:
  - live user corrections
  - new priorities
  - new files
  - new constraints
- Working name for this principle: **Live Memory Steering**
- Compact formal loop:
  - `M = Merge(State, ToolResults, UserUpdates, RetrievedContext)`
  - `T = GenerateNextTask(M, W, D)`
  - `R = Execute(Decision(M, T, W, D))`
  - `State = Update(State, R)`
  - repeat until done

## Memory layering
- Strong design rule: memory should likely have layers:
  1. **Stable memory**
     - identity
     - project rules
     - preferences
     - architecture
  2. **Task memory**
     - current work state
     - what was done
     - current subgoal
     - tool results
  3. **Live input memory**
     - fresh user steering
     - corrections
     - new priorities
     - new files
     - new constraints
- Each loop should ask:
  - what is stable?
  - what is current?
  - what just changed?

## Claude-style repo comparison / implementation direction
- User asked about `https://github.com/leaked-claude-code/leaked-claude-code` and what it has that is better than the user’s philosophy.
- Claimed repo/system characteristics discussed:
  - tool-calling loops
  - memory layering (short-term + long-term)
  - hidden reasoning / scratchpad
  - agent orchestration
  - reflection / self-correction
  - task decomposition
  - system prompt engineering
  - tool result injection
  - execution guardrails
- Claimed strengths of Claude-style systems:
  - iteration under uncertainty
  - recovery from mistakes
  - observation/feedback loop
  - multi-step tool orchestration
  - open-ended exploration
- Claimed strengths of user’s philosophy:
  - clarity
  - control
  - determinism
  - inspectability
  - engineering-grade structure
  - explicit inclusion of **Why (W)** and **Definition of Done (D)**
- Main conclusion reached:
  - user’s philosophy is a **better foundation / core intelligence model**
  - Claude-style systems are better at **loop mechanics / operational maturity**
  - best direction is to **combine both**: keep AP’s decision kernel and add iterative feedback/observation loops

## AP v2 / loop upgrade direction
- Recommended upgrade: do **not** replace the formula; wrap it in a loop.
- Suggested AP kernel evolution:
  - `while not D_satisfied:`
    - decide
    - execute
    - observe
    - update memory
    - refine task
- Important design point:
  - **Task should not be fixed**
  - `T_clear` should be regenerated from updated memory + purpose + done-state gap each cycle
- User wants the system to allow **new information to be added while the AI is looping**
  - that new info should go into memory/state
  - the next loop should pick it up naturally
  - this makes the system “live” and steerable mid-flight rather than a sealed run

## Implementation ideas discussed for a Claude-style agent architecture
- Generic architecture pattern described:
  - User Input → Agent Loop → LLM decision engine → Tool Selector → Tool Execution → Result Injection → Repeat
- Suggested components:
  - `Agent` controller with `run()` loop
  - `TOOLS` registry
  - `execute_tool(call)` dispatcher
  - context manager combining system prompt, memory, conversation
  - memory retriever (e.g. vector DB similarity search)
- Features identified as important to extract for AP:
  - iteration loop
  - observation layer
  - tool loop integration
  - reflection step
  - task decomposition
  - context builder
  - structured tool system
- Guardrail concept noted:
  - reject disallowed actions before execution

## User preference / architecture stance
- User wants to move from philosophy comparison into **extracting features and code patterns** from the Claude-style repo.
- User’s stated next direction:
  - “list the futures in this clouds code repo”
  - “we need what he has and there code behind it how they made it”
- User prefers the AP private build to stay:
  - free of unnecessary constraints
  - minimal and formula-driven
  - not over-abstracted
  - not hardcoded into bulky safety branches
- Implementation rule for the private build:
  - keep the formula as the control law
  - build the smallest engine needed to run:
    - memory → next task → decision → execute → update → repeat

## Human + machine division of labor
- User’s model: the system is a **hybrid intelligence system**
  - human provides **Why / intent / direction**
  - AI provides **logic / execution / structure**
- Key insight:
  - `Performance = Human_Quality × AI_Execution`
- User believes the system gives freedom because it does not constrain thinking and relies on meaningful Why + evolving Done.
- Important limitation:
  - AI does **not** truly own purpose or stakes
  - AI can simulate/infer Why, but the human provides the real Why
- Implication:
  - the system is **operator-dependent**
  - it is a cognitive amplifier, not a replacement for human intent
- User explicitly believes this is acceptable for the private project and does not want the architecture to be over-protective for weak users.

## Done / completion evaluation
- Important correction preserved:
  - AI should not decide “done” by feeling; it should evaluate against `D = Definition of Done`
- Trust should be **structured trust**, anchored to D.
- AI can evaluate completion if D is explicit and checkable.
- Weak version to avoid:
  - “looks good, done”
- Correct version:
  - check whether current state satisfies the defined completion criteria
- Final loop shape:
  - while not `Done(M, D)`:
    - `T = GenerateNextTask(M, W, D)`
    - `R = Execute(Decision(M, T, W, D))`
    - `M = Update(M, R)`
  - `Done = Evaluate(M against D)`

## Done clarity / implied vs explicit
- User emphasized that **Done is well defined** when the task and purpose are clear.
- Key distinction preserved:
  - **Implied Done**: familiar bounded tasks like calculator, login page, CSV parser
  - **Explicit Done**: extra constraints like platform, features, style, units, etc.
- Important insight:
  - `Why` can sharpen or reveal `Done`
  - the AI can often infer a reasonable done-state from the object of the task plus the purpose
- Example pattern:
  - “make me a calculator” → done can often be inferred from basic calculator functionality
  - “make me a calculator so I can calculate sin()`” → done becomes more specific and checkable
- Core rule:
  - do not trust AI to “feel done”
  - trust it to verify done against `D`

## Human intent / meaning resolution
- User emphasized that surface requests can be ambiguous, e.g.:
  - “I need a robot for talking”
- The real intent may be:
  - “I just want to talk to someone”
- Important principle:
  - **Why defines reality of the task**
  - better AI can infer intent more accurately, but it still does not own the Why
- System implication:
  - AI should execute meaning correctly, not guess meaning blindly
  - stronger human clarity improves task generation and done detection
- Optional future refinement noted:
  - AI can ask: “Is this the real Why?”
  - useful for weak users, while keeping strong users fast

## Repo handling / storage
- User asked whether the leaked Claude code repo can be saved to their GitHub / cloud storage so it is not lost.
- Recommended options discussed:
  - fork it if allowed
  - clone and push to a personal repo for full control
  - download ZIP as a quick but less ideal option
- Suggested workflow:
  - clone repo locally
  - remove original remote
  - create a new GitHub repo under user account
  - push there
- Suggested repo organization:
  - keep it as a **reference / research** repo, not production base
  - separate reference material from the real AP system
  - example structure:
    - `AP/core/`
    - `AP/experiments/`
    - `AP/references/claude-agent/`

## Open next steps
- Extract the repo’s practical modules and map them into AP:
  - coordinator loop
  - context manager
  - tool registry/dispatcher
  - sub-agent mechanism
  - memory extraction/update
  - bridge/voice/proactive modes
- Define a concrete way to measure:
  - “closer to done”
  - “closer to why”
- Formalize the AP loop into a tiny implementation spec for Cursor / coding agents so they do not over-structure the system.
- Potential next module to design:
  - automatic `D` evaluator module that can:
    - check completion
    - detect partial completion
    - request another loop automatically