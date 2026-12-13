# Using Zhiyi day to day

> **English** | [繁體中文](using-zhiyi.zh-TW.md)

<p align="center"><img src="images/workflow.en.gif" width="880" alt="Zhiyi development loop: 1. Prototype (try ideas fast) → 2. Structure Map (stop, cut units) → 3. Zhiyi (KP1–KP4 rebuild) → 4. First Version (use, find gaps). Small fixes or features loop back from First Version to Structure Map to rebuild one unit; big changes or prototype fixes loop back to Prototype, then Structure Map, then Zhiyi again."></p>

<!-- Source: docs/images/render_workflow.py. Regenerate: OUT_DIR=docs/images python3 docs/images/render_workflow.py -->

## Before the prototype: work out the problem you are solving

Zhiyi aims to bring software development back to the traditional engineering process, while still using AI as a tool. Put AI in the right place, inside the right structure, and it is fast. Before any of that, though, comes a step that has nothing to do with Zhiyi itself and matters most: working out what problem you are solving.

Zhiyienv and Zhiyilink both started this way: find an engineering problem worth solving, one whose solution would help other people, then break it down step by step.

1. **Start from the current state and the pain points.** How do people handle this today? Where does it hurt?
2. **Ask why existing tools cannot do it.** Where is the hardest part? It is normal not to understand it the first time an AI explains it to you. Your job is to ask the right questions.
3. **A hard part usually means there is a trade-off to make.** Zhiyienv's trade-off, for example, was not to insist on catching every variable in fine detail, but to hold the boundaries, and to hand what it cannot decide back to the human and the AI rather than pretend to decide it.
4. **Decide that point, and the architecture follows.** Once the trade-off is settled, the structure map has its basic shape.
5. **Fill the gap; you do not have to replace anything.** Existing services and tools provide what they provide. Find the gap they leave, then think through the new problems that filling it will create.
6. **If it feels too hard, shrink the goal.** Make the problem small enough to understand, then look again: is there a more fundamental cause, or are several different states fighting each other? Work out what each of those states actually is.

This thinking is not only for new products. It applies just as much before fixing a bug or reworking an existing architecture.

## Prototype first, then hand it to Zhiyi

Zhiyi is not for trying ideas quickly. Build the first version as a prototype, the way you normally work, and bring Zhiyi in once you know where you are going.

1. **Use the prototype to answer "should this exist, and what should it be?"** Ask an AI to write it, edit it by hand, whatever is fastest. Ignore structure. The goal at this stage is to understand the requirements, not to ship.
2. **Once the prototype runs, stop.** Unless you are rushing a demo, there is no need to turn it into the real thing right away. You are building a product or a tool, so take the time to slow down and think through what you want: what problem it really solves, which behaviours must be right, and which cases you can ignore. This matters more than speed, because it sets the quality of the structure map.
3. **Bring what the prototype taught you into Zhiyi:**
   - the inputs and outputs it actually handled are the best source of test cases;
   - the edge cases it ran into belong in the spec;
   - the way the work naturally split up is a starting point for the units in the structure map, but review it rather than copy it.
4. **Do not move the prototype's code across.** Let Zhiyi rebuild from the structure map, and keep the prototype as a reference, for example by running both on the same input and comparing the results.
5. **Leave the parts that do not need structure in the fast lane** (see "Where Zhiyi Fits" below).

**What to expect on speed:**

| Stage | Speed | Why |
|---|---|---|
| Prototype | Fast | No structure, only finding out what is needed |
| First Zhiyi build | Slow | Writing the structure map, specs and test cases is the time spent thinking it through |
| Later fixes and features | Neither fast nor slow | A problem traces to one function in one unit, a fix only needs that unit's tests rerun, and discussing details has a shared vocabulary |

**Example:** Zhiyilink started as a small, rough Python prototype (v0.1). Once the direction was clear, it was thought through and written up as a structure map, then rebuilt with Zhiyi as 7 Rust units (v0.2). When v0.2.2 found that brace matching in Rust functions was wrong, the problem traced straight to the `readers_rust` unit. Adding one function, `rust_line_braces`, and its test cases fixed it, and no other unit had to change.

> **Practical guide:** How to test real-data limits with a 4-box `YES / NO / UNDECIDED / STOP CHECK` sheet—and when to re-scope or stop instead of building: [Prototype Before the Map](prototype-boundary.md).

## The right way to use it

1. **Go back and forth with the Maintainer on the map before any code exists.** Ask why different reference products are structured differently, which parts actually fit your needs, and what each unit must and must not do. The quality of this conversation sets the ceiling of the product.
2. **Watch, and interrupt.** If the Maintainer misreads you early, stop it then — don't wait for the pipeline. This is the single most important skill Zhiyi relies on.
3. **Read the signals Zhiyi raises**, even when you didn't stop anything:
   - the same keypoint failing **twice in a row**;
   - the Architect revising the **same design twice** (`check-design` or a KP2b audit `FLAG` keeps sending it back);
   - the Builder needing many sends for one function (`zhiyi py <unit>` counts them);
   - a complexity drift warning after the build, or a failure the board attributes to `MAINTAINER` or `ARCHITECT`;
   - the per-unit `audit_report.md` and the final report.

   Each of these usually means **the map or spec is wrong**, not the code.
4. **Fix upstream, then rebuild.** Correct `structure_map.md` / `spec.md`, delete the generated code, and rebuild. Don't patch the output by hand.

## Where Zhiyi Fits (80/20 Cooperative Mode)

Zhiyi is designed to sit **underneath** your existing AI tools and repositories, not replace your whole workflow:

- **Keep your fast 80% lane** (prototypes, UI, thin I/O shells, live ops) moving fast — lock existing codebases with **`zhiyi scope`** (per-worktree allow/forbid boundary, `FLAG` audit log, `BLOCK` commit rejection + desktop alert) so agents cannot silently modify neighbor files.
- **Run KP1–KP4 on the 20% load-bearing core** (pure business logic, parsers, pricing, state machines, guards) so those units stay permanently low-complexity and replaceable.
- **Add a stateless system-level Overall Auditor at two high-leverage checkpoints** via `[models.gate]` (e.g. read-only Claude in `command` mode — checks overall fit and major problems, never rewrite proposals):
  - **`zhiyi gate map <product_dir>`** before KP1 (`PASS / BLOCK`, optional non-blocking notes) to check whether `structure_map.md` fits its Usage without major structural problems.
  - **`zhiyi gate diff <product_dir>`** before PR/wrap-up (`PASS / FAIL / UNSURE`) to check cross-file changes against `structure_map.md`, `[guard]` (`strict`/`shell`) layers, and active `scope` rules.

## What Zhiyi can and cannot guarantee

Zhiyi hands control of development back to the engineer. For an ordinary small problem, fixing a bug with or without Zhiyi costs about the same in time and money; the difference is that every step stays understandable, traceable and changeable.

But Zhiyi cannot guarantee that you will not pay a high price later. How the product grows, how new features attach, where its core lies: these are product architecture decisions, and no harness can make them for you. Hand everything to Zhiyi without thinking about the overall architecture, and you will likely get a structure where every function is clean and the whole is still a mess.

Only you can guarantee that. What Zhiyi gives you is a process that keeps that thinking and judgement in your hands.

## More Tools

- **`zhiyi rules`** — declare per-path strictness (`strict`, `guarded`, `shell`, `sandbox`) without Zhiyi imposing an architecture. Templates: [`templates/structure-map/`](../templates/structure-map/).
- **`zhiyi board`** — zero-dependency web dashboard for products, units and pipeline status. `--lan` exposes it to your phone (token auth on by default). Its core was itself built with Zhiyi.
- **`zhiyi lang en | zh-TW`** — switch CLI and board language.
