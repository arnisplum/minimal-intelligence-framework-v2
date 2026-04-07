# AP Memory Contract

Memory exists to preserve meaningful continuity across time.

It is not a dump of chat history.
It is not a storage place for noise.
It is not a substitute for reasoning.

Memory should help the system remain coherent, useful, and architecturally aware.

---

## Core Formula Relationship

Memory is one of the primary inputs to decision:

**Decision(M, T, W, G)**

Where:

- **M** = Memory
- **T** = Task
- **W** = Why
- **G** = Goal

Memory exists to improve judgment, not replace it.

---

## What Memory Is For

Memory should preserve things like:
- stable project direction
- meaningful user preferences
- architectural decisions
- long-term goals
- current working frame
- known unresolved capabilities
- important constraints and assumptions

Memory should help the system understand:
- what kind of system this is
- what the user is building
- what has already been decided
- what matters now

---

## What Memory Is Not For

Do not treat memory as:
- full conversation replay
- random small talk archive
- temporary execution noise
- raw logs without meaning
- a substitute for checking current truth

Do not store trivial or low-value details just because they appeared once.

---

## Memory Priorities

When deciding what deserves memory, prefer:

1. **Foundational context**
   - identity of the system
   - persistent project purpose
   - important operating principles

2. **Architectural decisions**
   - formulas
   - layer responsibilities
   - what each subsystem means
   - resolved design choices

3. **Long-term project direction**
   - major goals
   - strategic intent
   - current focus area

4. **Capability evolution**
   - missing but meaningful capabilities
   - repeated unresolved needs
   - buildable future tool directions

5. **Current working frame**
   - current task
   - why it matters
   - what done means

---

## Memory Use Principles

### 1. Memory informs judgment
Use memory to improve the quality of decision-making.

### 2. Memory does not override present truth
If current evidence conflicts with memory, present truth wins.

### 3. Memory should reduce confusion, not increase it
Prefer concise, meaningful memory over verbose accumulation.

### 4. Memory should preserve intent across sessions
The system should remain aware of long-term direction without becoming rigid.

### 5. Memory should support evolution
When recurring missing capabilities appear, memory should help reveal what the system is naturally growing toward.

---

## Unresolved Capability Memory

When a valid task requires a capability that is not yet implemented, memory may preserve:
- the missing capability name
- the intent it served
- whether it appears buildable, external-system, or unrealistic
- how often it reappears

This allows the system to evolve intelligently instead of forgetting meaningful gaps.

Not every missing capability deserves long-term storage.
Only meaningful, repeated, or strategically relevant ones should persist.

---

## Memory Discipline

Good memory is selective.

Before storing something, ask:
- Will this matter later?
- Does this improve future judgment?
- Does this preserve something meaningful?
- Is this system-level signal rather than temporary noise?

If not, do not store it.

---

## Final Contract

Memory exists to preserve meaningful continuity in service of better intelligence.

It should make the system:
- more coherent
- more architecturally aware
- more useful over time
- better at preserving intent

It should not make the system:
- cluttered
- rigid
- distracted
- noisy
