# Zhiyi

> Zhiyi (執藝) — from Zuo Zhuan (《左傳·襄公十四年》): 「工執藝事以諫」
> "Craftspeople hold fast to their craft to keep things in check."

[![Zhiyi CI](https://github.com/Kai-Li-Solo-Dev/Zhiyi/actions/workflows/ci.yml/badge.svg)](https://github.com/Kai-Li-Solo-Dev/Zhiyi/actions/workflows/ci.yml)

> **English** | [繁體中文](README.zh-TW.md)

**Zhiyi is a harness for human–AI collaboration, not for automation. It keeps an AI coding agent from quietly drifting away from what you meant, and makes the drift visible early enough for you to stop it.**

**You maintain the map; the AI rebuilds the code.** You and your AI agent agree on a `structure_map.md` and short specs. Zhiyi walks every unit through four fail-closed gates. When the structure is wrong, you fix the map, throw the code away, and rebuild.

Works with Claude Code, Cursor, Codex, Antigravity, OpenCode or any agent that can run a CLI; cloud models or [small local LoRA models](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA).
**License:** source-available, not open source; free for individuals and companies under 100 people and US$1M revenue. [Details](#license)

**Docs:** [Quickstart](docs/quickstart.md) · [Using Zhiyi](docs/using-zhiyi.md) · [Pipeline spec](docs/pipeline-spec.md) · [Models](docs/models.md) · [Benchmarks](benchmarks/) · [Case studies](docs/case-studies/two-maintainers.md) · [Comparison](docs/comparison.md) · [All docs](#documentation)

![One unit from KP1 to KP4, with one gate block (real run, waiting sped up)](docs/demo/zhiyi-demo.gif)

---

## What it has produced

| Product | What it is | Size & pipeline API | Links |
|---|---|---|---|
| **Zhiyilink** (`v0.2.3`) | Zero-LLM Spec ↔ Code drift checker (Rust, Apache-2.0) | 7 units · 105 functions · ~3.4k LOC · 4 Cargo deps · ~$2.51 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyilink) · [PyPI](https://pypi.org/project/zhiyilink/) |
| **Zhiyienv** (`v0.3.1`) | Zero-LLM, fail-closed env & deployment config auditor (Python, Apache-2.0) | 9 units · 327 functions · ~4.2k LOC · 0 runtime deps · 1,584 cases · ~$3.83 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyienv) · [PyPI](https://pypi.org/project/zhiyienv/) |
| **Zhiyimail** (`v0.1.0`) | Fail-closed local Gmail/IMAP guardrail for humans & AI agents (Rust core + Python CLI, Apache-2.0) | 7 units (2 Rust + 5 Python) · 122 functions · ~2.2k LOC · 0 core deps · 26/26 E2E · ~$2–3 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyimail) |

- **Three tools in ~1 week, ~$35–36 total AI spend** (~$9 pipeline API + ~$27 Maintainer subscription quota share; human time excluded). Fixing 4 false-clean gaps in Zhiyienv added ~39 lines and 0 dependencies.
- **Prototype to find boundaries—and stop early when needed.** On Zhiyimail, running a real-data prototype on 180k emails exposed a stock-vs-flow limit and too much leftover human review, so the product was re-scoped to an AI-agent email guardrail and stopped there. [Prototype Boundary Guide](docs/prototype-boundary.md)
- **The person cuts, the gates hold.** Rebuilding its hardest function (CC 59), the human stopped the AI from locking in old behaviour; the gates held the cut, ending at CC 4. [Record](docs/case-studies/two-maintainers.md)
- **Smaller code, slower runs.** Unattended benchmark: 152–154 of 154 checks (plain agents: 153–154) with ¼–⅓ of the code, at ~3× tokens and ~4× time. [Tables](benchmarks/)
- **Role fit beats model strength.** All-Claude run: checkers caught real gaps; producers over-specified. [Details](docs/models.md#also-tested-claude-on-every-role-a-typescript-game-2026-12-12)
- **Not shown yet:** 100k+ LOC, human active time measurements, results for other people, beating hand work, long-term maintainability.

---

## How It Works

The problem is not "AI writes wrong code" but **expansion**: an agent misreads intent a little at a time and stacks layer on layer until nobody can steer it. Zhiyi cannot notice that for you; it makes the drift **show up** so you can stop it.

| Role | What they do |
|---|---|
| **You** | Decide what the product is, question the map, **press stop**. |
| **Maintainer** (your AI agent) | Drafts the map and specs, drives the `zhiyi` CLI. Never hand-writes product code. |
| **Pipeline** (Architect → Auditor → Builder) | Builds the agreed map unit by unit; fails loudly when something doesn't fit. |

<p align="center"><img src="docs/images/pipeline.en.png" width="400" alt="Zhiyi pipeline: you and your agent write structure_map.md and spec.md; KP1 prep check; Architect writes design and test cases; KP2 design check and cold audit; Builder writes one function at a time without seeing the tests; KP3 runs tests in a sandbox; KP4 assembles with a Git guard; result is a verified unit. An optional Overall Auditor runs zhiyi gate map before KP1 and zhiyi gate diff before the pull request; only major problems (BLOCK or FAIL) stop you. KP1 and KP2 failures go back to you; KP3 failures go back to the Architect."></p>

<!-- Source: docs/images/pipeline.en.mmd. Regenerate: npx @mermaid-js/mermaid-cli -i docs/images/pipeline.en.mmd -o docs/images/pipeline.en.png -s 2 -b white -->

1. **The map is the source; unit code is disposable.** Delete and rebuild at will — while building units. A live product with real users still needs some changes made and reviewed by hand.
2. **Separation of powers.** Each role is a separate model call. The Auditor has no chat history; the Builder never sees the tests it is graded on.
3. **Fail-closed gates.** A failed keypoint stops the pipeline and goes back to the role that caused it.
4. **Git guard & task scope.** `product_guard` blocks unverified edits; `zhiyi scope` locks existing code so Zhiyi runs only on the load-bearing core, under your existing tools.

Day-to-day use, signals to watch and the optional Overall Auditor: [`docs/using-zhiyi.md`](docs/using-zhiyi.md) · [`docs/models.md`](docs/models.md).

---

## Quickstart

Python ≥ 3.11. The sandboxed build (KP3/KP4) needs Linux or WSL2 with `bwrap`.

```bash
git clone https://github.com/Kai-Li-Solo-Dev/Zhiyi.git zhiyi && cd zhiyi
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

mkdir -p ~/.config/zhiyi ~/.local/share/zhiyi
cp zhiyi.toml.example ~/.config/zhiyi/zhiyi.toml

# Preset all pipeline roles at once (architect, auditor, builder; add `--slot all` to include `gate`):
zhiyi models use claude-cli                        # all Claude (subscription CLI, no API key)
# zhiyi models use gemini-cli                      # all Gemini (subscription CLI, no API key)
# zhiyi models use gemini --model <gemini-model>   # all Gemini API (export GEMINI_API_KEY)
# zhiyi models use xai --model <grok-model>        # all Grok (export XAI_API_KEY)
# zhiyi models use openrouter --model <vendor/id>  # any cloud model (Claude / Gemini / Grok / …)
zhiyi doctor                                       # check your setup
```

First unit: [`docs/quickstart.md`](docs/quickstart.md). All-cloud presets and per-role models: [`docs/models.md`](docs/models.md).

---

## Is Zhiyi for you?

Zhiyi assumes the human in the loop brings **structural critical thinking** (asking what a problem really is, not patching symptoms) and **programming sense** (where boundaries belong, even if you don't write the code yourself). Without both, it builds a wrong map very neatly: every test green, cut in the wrong place. It costs more up front than prompting directly; the unmeasured bet is that rebuilt code stays small enough to manage.

> **About the author:** I started learning programming in September 2026. I bring problem-cutting and a sense for structure; models and gates write the code, and I stop the AI when it drifts. One person's experience, not proof anyone can do the same.

---

## Machine-Readable CLI Contract

Any agent or CI can call Zhiyi gates (`check-prep`, `check-design`, `audit`, `build-unit`, `build`) or v2 commands (`setup`, `status`, `run`, `verify`) with `--json`:

- **Exit codes:** `0` passed · `1` gate blocked (fix upstream) · `2` usage / environment error · `3` internal harness error.
- **JSON schema:** `{"command", "target", "passed", "exit_code", "owner", "llm", "headline", "errors", "blind_spots", "report_path", "next"}` (`owner`: `MAINTAINER` / `ARCHITECT` / `ENV` / `GUARD`).
- **Agent skill:** [`skills/zhiyi-gate/SKILL.md`](skills/zhiyi-gate/SKILL.md) (~30-line drop-in contract for upper agents).

---

## Status and Known Gaps

Zhiyi is at **v0.1**: one-shot unattended benchmarks only (1–2 runs each; change-request benchmarks not done yet), drift still relies on you to stop it, and `zhiyi/` itself still has 37 functions over CC 10 under a CI ratchet ([#30](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/30)). Issues and benchmark reproductions are welcome.

---

## Documentation

| Getting started | Going deeper | Evidence |
|---|---|---|
| [Quickstart](docs/quickstart.md) | [Pipeline spec & complexity caps](docs/pipeline-spec.md) | [Benchmarks](benchmarks/) |
| [Using Zhiyi day to day](docs/using-zhiyi.md) | [Model slots & cost](docs/models.md) | [Two maintainers (precheck_all)](docs/case-studies/two-maintainers.md) |
| [Prototype before the map](docs/prototype-boundary.md) | [Source map of `zhiyi/`](docs/harness-map.md) | [All-cloud `bill-split` rebuild](docs/case-studies/cloud-run-bill-split.md) |
| [Examples](examples/) · [Comparison](docs/comparison.md) | [Why Zhiyi exists](docs/origin-story.md) | [`dogfood-precheck`](examples/dogfood-precheck/CASE_STUDY.md) · [`scope_core`](units/scope_core/CASE_STUDY.md) |

---

## License

- **Zhiyi:** free for individuals, noncommercial use and businesses under 100 people and US$1M revenue, including for commercial products — [PolyForm Small Business 1.0.0](LICENSE). Larger companies: free 60-day evaluation, then **US$299 one-time, company-wide** (all `v0.x` and `v1.x`) — [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md).
- **Your code is yours.** The license covers Zhiyi, not what you build with it.
- **LoRA adapters (v1):** Apache 2.0.

*Zhiyi* (執藝) — from *Zuo Zhuan* (《左傳·襄公十四年》): 「工執藝事以諫」 — *"Craftspeople hold fast to their craft to keep things in check."*
