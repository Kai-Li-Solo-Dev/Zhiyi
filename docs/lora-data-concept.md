# Classical Reasoning CPT & LoRA Guide (Concept, Method, Failures & Q&A)

> **English** | [繁體中文](lora-data-concept.zh-TW.md)

Zhiyi does not treat local small models as "cheaper clones of frontier models."
Instead, Zhiyi pairs **external deterministic discipline** with **small models
trained on classical critical-thinking loops** — achieving surprising
cross-domain transfer even at **4B** and **12B** scale.

This guide documents **our first principles, dataset structure, real failures,
and a practical Q&A** for anyone who wants to CPT / LoRA-train their own models
for Zhiyi or fork the methodology.

> Ready to use our pre-trained adapters? Download the lightweight `.gguf` LoRAs from **[`Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA`](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA)** on Hugging Face.
> Ready to author your own dataset? See **[`docs/cpt-authoring-template.md`](cpt-authoring-template.md)** for a bad-vs-good format example, JSONL schema, and 4-step training checklist.

---

## 1. First Principles: Why Post-Industrial Data Fails

Most modern training corpora are **post-industrial**: papers, documentation,
and merged repositories where every false start, doubt, and structural rethink
has been scrubbed away.

- Models trained on finished artifacts learn **what a polished answer looks
  like**, not **how to think when information is incomplete**.
- Unlike human cognition — which starts with high processing cost, progressively
  compresses fundamentals, and dynamically indexes memory through associative
  links only when a reasoning loop needs it — current Transformers pack massive
  static knowledge into fixed weights and suffer attention dilution as context
  grows. Expecting "zero hallucination + infinite context" from scaling alone
  fights the grain of the architecture.

**Zhiyi's response is two-sided**:
1. **Move memory and enforcement outside the model** (Git, `structure_map.md`,
   `product_guard`, `KP1 -> KP4`).
2. **Train the model's reasoning loop itself** using classical master-apprentice
   narrative examples — not benchmark coding drills.

---

## 2. The Method: Level 1 & Level 2 Classical CPT-Style LoRA

> **Terminology note**: We use **CPT-style narrative data, trained via LoRA (SFT-style setup)** to preserve base model capabilities rather than full-parameter continual pre-training that risks catastrophic forgetting.

Rather than feeding thousands of synthetic coding Q&A pairs, our curriculum
is built from **history and real-world events**, written as narrative
teacher-student dialogues (inspired by classical Chinese commentary/mentorship
tradition) that expose the author's real internal critical-thinking loop:

### Level 1 — Foundation Reasoning Loop (3 Foundation + 7 Applied Examples)
- **3 Foundation Examples** explicitly demonstrate three core lenses:
  1. **Macro (宏觀)**: Seeing the whole system, incentives, and structural boundaries.
  2. **Micro (微觀)**: Zooming into concrete mechanics, edge cases, and failure points.
  3. **Macro ↔ Micro Synthesis**: Moving back and forth between both lenses to
     verify whether a local decision breaks the whole (or vice versa).
- **7 Applied Examples**: Diverse historical and real-world scenarios applying
  that exact loop under different constraints and incomplete information.
- **Role Match — 4B Code Builder (`Gemma 4 E4B CPT-LoRA`, Level 1)**:
  - Even though the Level 1 curriculum contains **zero software-engineering
    drills**, acquiring the disciplined reasoning loop allows a 4B model —
    locked inside Zhiyi's narrow per-function card — to **rival / approach
    cloud models like DeepSeek on tightly scoped, single-function cards**
    (e.g., 7/7 functions passing blind on the first pass in our Zhiyi Board
    dogfooding run at \$0 marginal cost).

### Level 2 — Direct, Higher-Difficulty Reasoning Loops
- Harder, more direct scenarios with sharper contradictions, deceptive surface
  consistency, and tighter verification discipline.
- **Role Match — 12B Cold Auditor (`Gemma 4 12B CPT-LoRA`, Level 1 + Level 2)**:
  - Runs at **KP2b** with **zero conversation history**, reading `structure_map.md` +
    `spec.md` + `design.md` cold.
  - **Empirical blind-test signal**: Adding Level 1 + Level 2 raised our 12B
    model's 161-item blind structural judgment benchmark from **133 → 138**,
    and enabled cold cross-document drift detection without ever being trained
    on a code-review benchmark.

---

## 3. Training Economics: Consumer GPU Inference + Ephemeral RunPod Training

You do **not** need an enterprise cluster to train Zhiyi adapters. Our entire
workflow is pocket-money scale for an individual developer:

- **Inference (Local)**: Runs on consumer GPUs (e.g., RTX 2060 for 4B Builder,
  RTX 3060 12GB for 12B Auditor — or 0 GPU in Full Cloud mode).
- **Training (Ephemeral Cloud Pod)**: Rent an on-demand GPU pod (such as
  **RunPod**), run the short LoRA job, download the resulting `.gguf` /
  adapter weights, and **terminate the pod immediately**.
- **Actual Time & Cost**:
  - A single Level 1 / Level 2 LoRA run takes **~10–30 minutes** on a single
    cloud GPU.
  - An entire iteration cycle (multiple learning-rate / layer ablations) costs
    roughly **\$10–\$20 USD total** — completely accessible to solo developers.

---

## 4. What Failed: The `Inkling` / `k08` Negative Case Study

We intentionally document what did **not** work so you don't burn GPU weeks
repeating it:

- **What we tried**: Training **Inkling-2-Mini** (and its LoRA iteration
  **k08**) to follow Zhiyi's terse, fail-closed engineering discipline.
- **What happened**:
  - Inkling's base model was originally trained with an expansive,
    conversational, free-form bias — the **exact opposite** of Zhiyi's
    constraint-first behavior.
  - `k08` improved slightly on simple tasks, but **collapsed in Architect and
    complex constraint roles** (ignoring negative rules, sprawling structure,
    long non-converging reasoning loops).
- **The Lesson**:
  > **Understand what a base model naturally wants to do *before* you train it.**
  > The further a base model's natural grain is from your harness, the harder
  > and more fragile every training step becomes. You *might* brute-force an
  > opposite-direction model with heavy CPT, but choosing a base model whose
  > grain aligns with your goal and sharpening it with Level 1/2 CPT is vastly
  > more reliable.

---

## 5. Practitioner Q&A: CPT-ing Your Own Model

### Q1: Why use historical / real-world events instead of programming problems?
Because programming problems teach syntax patterns and surface idioms, which
modern base models already know. What small models lack is **structural
judgment under ambiguity** — knowing when to zoom out (macro), when to zoom in
(micro), and when to stop and flag a contradiction. Historical and real-world
cases isolate that cognitive loop cleanly, and it transfers directly to code
and architecture once Zhiyi constrains the task format.

### Q2: My dataset is small (dozens of carefully written examples, not 100k rows). Will CPT even work?
Yes — **density and honesty of the reasoning trace beat volume**. A small set
of deeply authentic, hand-authored Level 1 / Level 2 narratives shifts a
model's reasoning prior far more cleanly than 50,000 scraped or synthetic Q&A
pairs. Keep learning rate conservative (e.g. `1e-5`–`2e-5`, 1–2 epochs) so you
reshape the reasoning loop without destroying base language/coding capability.

### Q3: How do I test if a base model is worth CPT-ing before spending GPU hours?
Run the **untouched base model** zero-shot on 5–10 real Zhiyi unit cards first
and measure:
1. Does it respect `must_not` / negative constraints without arguing?
2. How many self-questioning turning points appear in its reasoning? (High
   thrashing on clear cards = misaligned base bias.)
3. Does it converge to short, clean functions?
If the base model fights every constraint (like Inkling did), switch base
models instead of trying to train away its core personality.

### Q4: Should I mix Level 1 and Level 2 together, or train in stages?
Build and validate **Level 1 first**. Verify that your model stays coherent,
respects boundaries, and transfers to narrow tasks (Builder). Only then add
**Level 2** (layered or staged) for heavier cross-document judgment roles
(Auditor). If Level 2 makes a small 4B model over-think simple tasks, keep 4B
at Level 1 and reserve Level 2 for 12B+.

### Q5: How do I know my CPT actually taught the thinking loop (and didn't just memorize my examples)?
Test **strictly out-of-domain**:
- Train on historical / real-world reasoning narratives.
- Evaluate on **unseen software specs** via `zhiyi audit` (KP2b) and
  `zhiyi build-unit` (KP3).
- Check two concrete signals: (a) does it catch real planted contradictions
  with `VERDICT: FLAG` instead of rubber-stamping `PASS`? (b) on Builder cards,
  does it pass unit tests within complexity limits (`<= 25 lines`, `C901 <= 6`,
  `nesting <= 3`)?

### Q6: Why separate 4B (Level 1) for Builder and 12B (Level 2) for Auditor?
Because the two roles require opposite cognitive postures:
- **Builder (4B, Level 1)**: Narrow focus, zero drift, fast execution on one
  function card at `temperature = 0.0`.
- **Auditor (12B, Level 2)**: Broad cross-document skepticism across
  `structure_map.md`, `spec.md`, and `design.md` with zero chat history.
Separating weights physically enforces separation of powers.

### Q7: Do I *have* to train a local model to use Zhiyi?
**No.** Zhiyi's **Standard Mode** runs 100% on cloud OpenAI-compatible APIs
with 0 GPU (`zhiyi.toml` -> `mode = "cloud"`). Externalizing memory,
enforcing KP1–KP4, and isolating the Auditor cold already eliminates most
long-context decay even on commercial cloud models. Local CPT/LoRA is your
path to \$0 marginal cost, offline independence, and deeper behavioral alignment.

### Q8: Is this methodology tied to a specific vendor (e.g., Google / Gemini or DeepSeek)? What about On-Policy data?
**No — the methodology is strictly vendor-agnostic and On-Policy first.**
- **On-Policy principle**: What matters is not which commercial model helps
  you draft scenarios or run tests, but that the final reasoning traces you
  train on stay close to the **target base model's own policy/distribution**
  instead of forcing a foreign model's verbose style onto it (which is exactly
  why `Inkling` failed).
- **Swap freely**: If platform terms or regional access prevent you from using
  a specific cloud API (for example, avoiding Google APIs or using only
  DeepSeek / local models), every step of Zhiyi — Maintainer, Architect,
  Auditor, Builder, and CPT dataset authoring — works with alternative
  providers or fully local open-weight models.

---

## 6. Licensing & Base Model Compliance

- The v1 companion LoRA weights released by Zhiyi are licensed under the
  [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) (free for everyone, including commercial use).
  Future adapter versions will state their own license.
- **Base Model (Gemma 4 — Apache 2.0)**: These adapters target Gemma 4 base
  models, which are licensed by Google under
  [Apache 2.0](https://ai.google.dev/gemma/apache_2). Base weights are not
  bundled; the adapter weights and the base model each carry their own Apache 2.0 notice.
