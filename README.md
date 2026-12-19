# Zhiyi

> Zhiyi (執藝) — from Zuo Zhuan (《左傳·襄公十四年》): 「工執藝事以諫」  
> "Craftspeople hold fast to their craft to keep things in check."

[![Zhiyi CI](https://github.com/Kai-Li-Solo-Dev/Zhiyi/actions/workflows/ci.yml/badge.svg)](https://github.com/Kai-Li-Solo-Dev/Zhiyi/actions/workflows/ci.yml) [![PyPI](https://img.shields.io/pypi/v/zhiyi.svg)](https://pypi.org/project/zhiyi/)

> **English** | [繁體中文](README.zh-TW.md)

**Zhiyi is a fail-closed harness for human–AI collaboration, not unattended automation.**  
It stops AI coding agents from quietly drifting away from what you meant — and makes drift visible early enough for you to cut it.

**You own the map; the AI rebuilds the code.** Agree on `structure_map.md` and short unit specs. Zhiyi guards every unit through deterministic, zero-LLM gates, real sandboxes (`bwrap` / `seatbelt`), and zero-history role isolation.

- **v0.2.0:** Rebuilt from scratch around a **three-tier dichotomy** — 14 zero-I/O pure-stdlib Core units (`CC <= 6`, `nesting <= 3`, `<= 25` lines/fn, 853 blind cases), thin Glue, and 5 swappable Skills. **Zero third-party Python dependencies** (Python `>= 3.11`).
- **License:** Source-available, free for individuals and companies under 100 people and US$1M revenue. [Details](#license)

**Docs:** [AI Agent Playbook](docs/agent-playbook.md) · [Quickstart](docs/quickstart.md) · [Modes & Models](docs/models.md) · [Using Zhiyi](docs/using-zhiyi.md) · [Architecture](structure_map.md) · [Examples](examples/) · [All docs](#documentation)

![One unit from KP1 to KP4, with one gate block (real run, waiting sped up)](docs/demo/zhiyi-demo.gif)

---

## What it has produced

- **[Zhiyi `v0.2.0`](structure_map.md)** — Rebuilt itself (`-50%` LOC, `0` deps, all Core `CC <= 6`). · [Case study](docs/case-studies/v020-rebuild.md)
- **[Zhiyimap](https://github.com/Kai-Li-Solo-Dev/Zhiyimap)** — Zero-LLM repo structure map & citation verifier. · [PyPI](https://pypi.org/project/zhiyimap/)
- **[Zhiyilink](https://github.com/Kai-Li-Solo-Dev/Zhiyilink)** — Zero-LLM Spec ↔ Code drift checker (Rust). · [PyPI](https://pypi.org/project/zhiyilink/)
- **[Zhiyienv](https://github.com/Kai-Li-Solo-Dev/Zhiyienv)** — Fail-closed env & config auditor. · [PyPI](https://pypi.org/project/zhiyienv/)
- **[Zhiyimail](https://github.com/Kai-Li-Solo-Dev/Zhiyimail)** — Fail-closed local Gmail/IMAP guardrail (Rust + Python).

Detailed metrics, costs, and rebuild logs → [Case Studies](docs/case-studies/v020-rebuild.md) · [Benchmarks](benchmarks/).

---

## 3 Ways to Use Zhiyi

- **Host Agent (Zero-API)** — Use Zhiyi as a CLI / MCP guardrail inside Antigravity, Claude Code, or Cursor, with zero-history subagents.
- **All Cloud API** — Run roles via cloud APIs (DeepSeek, OpenRouter, etc.) for low-cost batch or CI runs.
- **Hybrid (Cloud + Local GPU)** — Keep reasoning in the cloud and offload single-function builds to a local `llama-server`.

Setup, Zero-History rules, and local GPU flags → [`docs/models.md`](docs/models.md).

---

## Quickstart

Requires **only Python `>= 3.11`** to start (zero third-party deps). The three companion tools (`Zhiyimap`, `Zhiyilink`, `Zhiyienv`) and `bwrap` / `seatbelt` are optional for `guided` local exploration (`bwrap` / `seatbelt` is required for sandboxed KP3/KP4 builds; native Windows fails closed honestly without unsandboxed fallback).

```bash
pip install zhiyi          # or: pip install -e .
zhiyi setup                # creates zhiyi.toml, .zhiyi/, units/ and runs doctor
zhiyi doctor --json        # verifies sandbox, 5 toolchains, and 3 companion bridges
zhiyi config show          # inspects layered effective configuration
zhiyi verify               # guided preset (default); use --preset strict before PR
```

Run a full unit (`check-prep → decide → design → audit → build → verify → board`): [`docs/quickstart.md`](docs/quickstart.md) · [`examples/`](examples/).

---

## Is Zhiyi for you?

Zhiyi assumes the human brings **structural critical thinking** (cutting the real problem instead of patching symptoms) and **programming sense** (knowing where boundaries belong). Without both, it builds a wrong map very neatly. It is **not** meant for 10-minute throwaway prototypes; it is built for software you intend to maintain.

> **About the author:** I started learning programming in September 2026. I bring problem-cutting and structural sense; models and deterministic gates write and verify the code, and I press stop when it drifts.

---

## Status (v0.2.0)

- **Ready now:** 14 pure-stdlib Core units (`CC <= 6`), Tier-1 `bwrap` sandbox (network deny, `/tmp` & `$HOME` secret isolation), all 13 CLI/MCP commands (including `zhiyi config`), sandboxed `zhiyi build` for **5 built-in languages** (`Python`, `Rust`, `TypeScript`, `Go`, `C`) + custom `[lang.<name>]` presets, `expansion_guard`, native `api` / `cli` / `local_zone` transports, and live bridges for `Zhiyimap` / `Zhiyilink` / `Zhiyienv`.
- **Next (v0.2.x / v0.3.0):** `verify --only review/acceptance` pipeline wiring, Phase-1/Phase-2 `benchmarks/` reruns, and optional high-level `zhiyi run` orchestration.

---

## Documentation

| Start here | Deep dives | Evidence & History |
|---|---|---|
| [**AI Agent Playbook (Start Here)**](docs/agent-playbook.md) · [Quickstart & CLI Contract](docs/quickstart.md) | [3 Modes, Zero-History & Local GPU](docs/models.md) | [Benchmarks](benchmarks/) |
| [Daily Workflow & 3-Tool Ecosystem](docs/using-zhiyi.md) · [`zhiyi-trio` Skill](skills/zhiyi-trio/SKILL.md) | [Architecture & 5 Invariants](structure_map.md) | [v0.2.0 Rebuild (-50% LOC)](docs/case-studies/v020-rebuild.md) · [Two Maintainers](docs/case-studies/two-maintainers.md) |
| [Examples](examples/) · [Comparison](docs/comparison.md) | [Why Zhiyi Exists](docs/origin-story.md) | [LoRA Data Concept](docs/lora-data-concept.md) · [CPT Template](docs/cpt-authoring-template.md) |

---

## License

- **Zhiyi:** Free for individuals, noncommercial use, and businesses under 100 people and US$1M revenue, including commercial products — [PolyForm Small Business 1.0.0](LICENSE). Larger companies: free 60-day evaluation, then **US$299 one-time, company-wide** (`v0.x` and `v1.x`) — [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md).
- **Your code is yours.** The license covers Zhiyi, not what you build with it.
- **Companion tools (`Zhiyimap`, `Zhiyilink`, `Zhiyienv`, `Zhiyimail`) & LoRA adapters:** Apache-2.0.
