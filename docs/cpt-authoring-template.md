# CPT-Style Narrative Authoring Template & 4-Step Checklist

> **English** | [繁體中文](cpt-authoring-template.zh-TW.md)

> **Notice**: The sample below is an **illustrative format guide only**. Do not
> use this sample as training data — author your own original reasoning
> narratives in your own voice so the model learns *your* critical-thinking
> loop cleanly and complies with all model terms.

This template shows how to structure your own **Level 1 (3 Foundation + 7
Applied)** and **Level 2** datasets for Zhiyi's CPT-style LoRA training.

---

## 1. Bad vs. Good: Finished Artifact vs. Thinking Loop

Take a well-known public historical case: **WWII aircraft bullet-hole analysis
(survivorship bias)**.

### Bad (Post-Industrial Finished Answer — *Do NOT write like this*)
```text
User: Where should we add armor to returning bombers with bullet holes on their wings?
Assistant: Because of survivorship bias, you should reinforce the engines and fuel
tanks where returning planes have no bullet holes, since planes hit there never returned.
```
*Why this fails*: It jumps straight to a textbook label ("survivorship bias")
and erases the actual reasoning loop. The model learns a trivia answer, not how
to think when it meets an unfamiliar software spec.

### Good (Classical Master-Apprentice Reasoning Loop — *Write like this*)
```text
User: The returning bombers are riddled with bullet holes on the wings and tail,
but almost none on the engines. Shouldn't we armor the wings first?

Assistant: Pause before touching the wings. Let's walk the loop from both ends:

[Micro — Look at the raw observation]
Every plane sitting in this hangar survived the flight home. The holes on the
wings prove one concrete mechanical fact: a plane can take hits there and still
fly back.

[Macro — Check what is missing from the whole system]
Now zoom out to the entire squadron that took off, not just the hangar. Where
are the planes that did NOT return? Our sample is censored — we are only
measuring survivors.

[Macro <-> Micro Synthesis]
If enemy fire is roughly distributed across the airframe, why are the engines
and fuel lines untouched on every returning plane? Because hits there are fatal:
those planes never entered our dataset.

[Actionable Rule]
Never optimize from visible symptoms alone. First ask: "Which failure cases
disappeared before reaching my table?" Armor the untouched critical organs
(engines/cockpit), not the scars that proved survivable.
```
*Why this works*: Even without a single line of Python, this exposes the exact
cognitive posture (`Micro -> Macro -> Synthesis -> Stop & Verify`) that
transfers directly to **Code Builder (Level 1)** and **Cold Auditor (Level 2)**.

> **Anti-template warning**: The `[Micro]` / `[Macro]` / `[Actionable Rule]`
> brackets above are **only visual labels to explain the reasoning structure**.
> When authoring your real training JSONL, write in **natural, flowing prose**
> without fixed bracket tags — otherwise the model will overfit to spitting out
> rigid headings instead of internalizing the thinking loop.

---

## 2. Planning Your Own Level 1 Set (10 Hand-Authored Examples)

| Slot | Count | What to Author (Your Own Historical / Real-World Cases) |
|---|---|---|
| **Foundation 1 (Macro)** | 1 | A case where zooming out to system incentives / boundaries reveals the real cause |
| **Foundation 2 (Micro)** | 1 | A case where inspecting one concrete physical/logical mechanism exposes a hidden flaw |
| **Foundation 3 (Macro ↔ Micro)** | 1 | A case where alternating between whole-system view and local detail resolves a contradiction |
| **Applied Scenarios** | 7 | Diverse real-world / historical decisions under incomplete info, false signals, or trade-offs |

For **Level 2** (for 12B+ Cold Auditor roles), add a second set of sharper,
harder scenarios where the surface argument sounds completely reasonable yet
hides a structural contradiction.

---

## 3. Standard Training File Format (`train_level1.jsonl`)

Store each narrative as one JSON object per line (standard chat-format JSONL
compatible with Axolotl, Unsloth, LLaMA-Factory, or `trl`):

```json
{"messages": [{"role": "user", "content": "Your scenario prompt here..."}, {"role": "assistant", "content": "Your step-by-step Macro <-> Micro reasoning narrative here..."}]}
```

---

## 4. Four-Step End-to-End Checklist

1. **Screen the base model zero-shot first**
   - Run the untouched base model on 5–10 real Zhiyi cards (`zhiyi build-unit` / `zhiyi audit`).
   - Confirm it respects negative constraints (`must_not`) and converges cleanly. If it fights every constraint (like `Inkling` did), pick a different base model before training.
2. **Author your Level 1 set (10 original examples)**
   - Write in your own natural critical-thinking voice; prioritize honesty of the reasoning steps over length or textbook jargon.
3. **Train a lightweight LoRA on an ephemeral GPU pod (e.g., RunPod)**
   - **Micro-batch size = 1** on tiny datasets (10–30 items) so the run actually gets enough gradient steps instead of collapsing into a handful of updates.
   - **Scale learning rate down as model size goes up** (higher for 4B, moderate for 12B, conservative for 27B+; LoRA rank `16–32` is a solid starting point).
   - **Tune epochs against the Step 4 out-of-domain blind test** rather than chasing a target training loss.
   - Convert adapter to `.gguf`, download it locally, and terminate the pod immediately (~10–30 min, pocket-money cost).
4. **Verify via strict out-of-domain blind tests**
   - Do **not** evaluate on your training stories.
   - Run `zhiyi audit` on unseen specs with planted contradictions (must emit `VERDICT: FLAG`), and `zhiyi build-unit` on unseen single-function cards (must pass blind within complexity limits: `<= 25 lines`, `C901 <= 6`, `nesting <= 3`).
