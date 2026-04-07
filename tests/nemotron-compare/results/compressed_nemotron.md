**Quick‑Reference Summary of the AP (AI‑Operating‑System) Design**

| Section | Core Decision / Outcome | What’s Still Open / Planned |
|---------|------------------------|-----------------------------|
| **1** | *Why* drives *Done*; AI never owns the Why. | – |
| **2** | Minimalism first – only the loop (`memory → task → decision → execute → update`) and a **Definition‑of‑Done (D)** are required. | – |
| **3** | “Done” is a **stopping condition**, not a failure case. | – |
| **4** | Trust the AI to verify *Done* against *D*, not to “feel done”. | – |
| **5** | Automatic **D‑evaluator** module will check if the current state satisfies the explicit D (or inferred D). | Design the evaluator API & config file. |
| **6** | **Why‑first mindset** – the user’s purpose is the anchor. | – |
| **7** | **Why‑Driven Task** template: surface request → inferred Why → task that directly satisfies it. | Build generic template for AP. |
| **8** | **Why‑layer** (optional) – AI asks “Is this the real Why?” to improve weak users. | Implement feedback layer. |
| **9** | **Repo handling** – clone, remove `origin`, create a clean `ap-claude-reference` repo. | Follow the recommended path. |
| **10** | **Calculator example** – Why = “I need to calculate sin()”. D = input accepted, sine computed correctly, result shown, unit clear. | Implement unit‑aware sin, UI, and D‑evaluation. |
| **11** | **Human‑machine thinking** – AI amplifies intent, never replaces it. | Extract useful parts from `leaked‑claude‑code`, map to AP, add evaluator & Why‑layer. |

---

### Immediate Next Steps (What to Do Next)

1. **Create the clean reference repo**  
   ```bash
   git clone https://github.com/your‑org/leaked-claude-code.git
   cd leaked-claude-code
   git remote remove origin
   git remote add origin https://github.com/your‑org/ap-claude-reference.git
   git push -u origin main
   ```
   *Structure:* `AP/core/`, `AP/experiments/`, `AP/references/claude-agent/`.

2. **Define the D‑evaluator API**  
   - **Command:** `ap eval` (or `ap check-done`).  
   - **Input:** Project spec (Why) + optional explicit D JSON.  
   - **Output:** `done`, `partial`, `error`.  

3. **Implement the Why‑Driven Task Generator**  
   - Parse user input → extract Why (e.g., “calculate sin”).  
   - Produce a task definition that directly addresses that Why.  

4. **Build the Why‑layer feedback**  
   - Prompt: “Is this the real Why? If not, clarify.”  
   - Store the clarified Why for later D‑evaluation.  

5. **Implement the calculator prototype**  
   - Unit‑aware `sin()` (detect degrees vs. radians).  
   - UI: input field → compute → display result with unit label.  
   - D‑evaluation: check all four criteria (input, correct computation, result shown, unit clear).  

6. **Extract useful components from `leaked‑claude‑code`**  
   - Identify any reusable reasoning or execution modules.  
   - Map them into AP’s `core/` folder; discard bloat.  

7. **Write a README**  
   - Explain the purpose, architecture, and how to run the evaluator.  

---

### Open / Planned Items (Long‑Term)

- **Persist D‑definition** (JSON/YAML) so users can edit it without touching code.  
- **Tool registry** – reusable actions (e.g., “run script”, “open file”).  
- **UI visualisation** – live loop state (memory, task, decision, execution).  
- **Multi‑project support** – handle a backlog of Why‑Driven Tasks.  
- **Robustness testing** – edge cases where Why is ambiguous or D is missing.  

---

### User Preferences & Philosophy (Recap)

- **Why‑first**: The system’s value is in clarifying the user’s purpose, not in generating extra features.  
- **Human‑AI collaboration**: Truth = Human Why + AI Reasoning; AI never owns the Why.  
- **Minimalism**: Keep the code light; only the loop and D are essential.  
- **Clarity over cleverness**: Strong Why → clear Done; AI should not guess.  
- **Truth = Human Why + AI Execution**: Correctness is bounded by the human‑provided purpose.  

---

**Bottom line:**  
The AP is a **human‑machine thinking system** that continuously executes tasks until the *Definition‑of‑Done* is satisfied, all anchored to the user’s explicit *Why*. The immediate work is to set up a clean repo, implement the evaluator, and build a simple “sin calculator” that demonstrates the full loop. Subsequent extensions will add a Why‑layer, tool registry, and richer UI.