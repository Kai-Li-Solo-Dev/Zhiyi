# Using Zhiyi Day to Day (v0.2.0)

> **English** | [繁體中文](using-zhiyi.zh-TW.md) · **Running as an AI agent?** Start with the 1-page [AI Agent Playbook](agent-playbook.md).

<p align="center"><img src="images/workflow.en.gif" width="880" alt="Zhiyi development loop: 1. Prototype (try ideas fast) → 2. Structure Map (stop, cut units) → 3. Zhiyi (KP1–KP4 rebuild) → 4. First Version (use, find gaps)."></p>

## 1. Before the Prototype: Cut the Real Problem

Zhiyi brings software back to engineering discipline while using AI where it is fast. Before touching Zhiyi, answer four questions:

1. **Where does it actually hurt today**, and why do existing tools leave that gap?
2. **What is the core trade-off?** (e.g. `Zhiyienv` chose to hold clear env boundaries and hand undecidable cases back to humans instead of pretending to guess every dynamic variable.)
3. **Fill the gap — don't rebuild the world.** Let existing tools do their job; cut only the missing layer.
4. **If it feels too hard, shrink the goal** until you can see which states are fighting each other.

Once the trade-off is clear, `structure_map.md` almost writes itself.

## 2. Prototype First, Then Rebuild with Zhiyi

Zhiyi is **not** for quick ideation. Explore fast first, then lock it down:

- **Prototype fast** (hand-edit, vibe-code, ignore structure) to learn what the product should actually be.
- **Stop once it runs.** Turn what the prototype taught you into specs, real edge-case inputs (`cases.json`), and clean unit boundaries in `structure_map.md`.
- **Rebuild from the map, don't copy prototype code across.** Keep the prototype only as an oracle to compare outputs against.
- **Starting from an existing codebase?** Run `zhiyimap scan` first to get a 1-second zero-LLM map of modules, imports, complexity hotspots, and env conflicts before writing `structure_map.md`.

| Stage | Speed | Why |
|---|---|---|
| Prototype | Fast | No structure — only discovering requirements |
| First Zhiyi build | Deliberate | Time goes into cutting the map, specs, and blind test cases |
| Later fixes & features | Predictable | Bugs trace to one function in one unit; rebuild one unit without touching the rest |

> See [Prototype Before the Map](prototype-boundary.md) for testing real-data limits and knowing when to stop early.

## 3. Daily Habits That Actually Matter

1. **Question the map before any code exists.** Challenge your Maintainer agent on unit boundaries — the map sets the product's ceiling.
2. **Keep downstream roles zero-history.** Shared chat history is a burden (context pollution, self-confirmation bias, `cases.json` leaks). Keep Maintainer in the main chat, and dispatch **Architect**, **Cold Auditor**, and **Code Builder** as fresh, zero-history subagents (or via `model_client`).
3. **Interrupt early and read drift signals.** Don't patch generated code by hand when you see:
   - the same keypoint failing twice in a row;
   - `zhiyi design` or `zhiyi audit` sending a unit back repeatedly;
   - `zhiyi build` failing complexity caps (`CC <= 6`) or needing repeated builder attempts;
   - `zhiyi status` or `zhiyi board` flagging drift.  
   These almost always mean **the map or spec is wrong**. Fix upstream (`structure_map.md` / `spec.md`), record decisions with `zhiyi decide`, and rebuild.

## 4. Where Zhiyi Fits (80/20 Cooperative Mode)

Sit Zhiyi underneath your existing tools rather than replacing them:

- **Fast 80% lane** (prototypes, UI, thin glue): stay nimble with **`--preset guided`** (missing tools and rule failures warn honestly without blocking your flow).
- **Load-bearing 20% core** (parsers, billing, state machines, guards): run full KP1–KP4 (`check-prep → design → audit → build`) so every core function stays `CC <= 6`, sandbox-tested, and sealed by `.build_manifest.json`.
- **Pre-PR gate**: run **`zhiyi verify --preset strict`**, and run a cold pre-PR audit (`zhiyi audit --mode diff`) using a **different model brand/family** from the one that wrote the code (e.g. wrote with Gemini → audit with Claude or DeepSeek; wrote with Claude → audit with Gemini or DeepSeek) to avoid shared model blind spots.

## 5. The 5 Non-Overridable Invariants & Built-in Guards

No preset or `zhiyi.toml` setting can disable these 5 baseline invariants:

1. **Sandbox Fail-Closed** — Tier-1 `bwrap` (Linux/WSL2) or `seatbelt` (macOS); native Windows fails closed without unsandboxed fallback.
2. **Role Isolation** — 5-role visibility whitelist and Code Builder empty-tmpdir, tool-disabled isolation.
3. **Synchronous Citation Verification** — `report_verify_core` checks auditor quotes verbatim and blocks relitigation of unchanged signed decisions.
4. **Executable PR Proof** — `paper` acceptance items work for KP1 only, never as PR proof.
5. **Sandboxed Custom Gates** — repo-level `[plugins.custom_gates]` always run inside `sandbox/runner.py`.

Built-in v0.2.0 guards and configuration:
- **`zhiyi config show` / `zhiyi config set <key> <value>`**: inspect or safely update layered `zhiyi.toml` settings (`[gates]`, `[budget]`, `[limits]`, `[plugins]`).
- **5 Language Presets + `[lang.<name>]`**: built-in sandboxed `check_cmd` & `test_cmd` for `python`, `rust`, `typescript`, `go`, `c`, extensible to any language in `zhiyi.toml`.
- **`expansion_guard`**: runs automatically during `zhiyi verify` to block Core reverse imports, enforce Glue line budgets, and catch unregistered units.
- **3-Tool Ecosystem** (`zhiyi doctor --strict` verifies all three; step-by-step workflow in [`skills/zhiyi-trio/SKILL.md`](../skills/zhiyi-trio/SKILL.md)):
  - **[Zhiyimap](https://github.com/Kai-Li-Solo-Dev/Zhiyimap)** (`v3.0+`) — pre-work library catalog (`scan` → `packs` → `get`/`importers` + `verify-report`) to narrow the working zone before opening source.
  - **[Zhiyilink](https://github.com/Kai-Li-Solo-Dev/Zhiyilink)** (`v0.2.3+`) — Spec ↔ Code drift checker (run `zhiyilink scan .` once to create `.zhiyilink.json`).
  - **[Zhiyienv](https://github.com/Kai-Li-Solo-Dev/Zhiyienv)** (`v0.3.1+`) — static env & config boundary auditor (`--mode service|cli|library`).

## 6. What Zhiyi Can — and Cannot — Guarantee

Zhiyi keeps every unit understandable, traceable, and replaceable. It **cannot** choose your product architecture for you: hand everything to AI without owning the overall structure, and you can still get a repo where every single function is clean while the whole system is a mess. Only the human holds that line; Zhiyi keeps the steering wheel in your hands.
