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

**Docs:** [Quickstart](docs/quickstart.md) · [Modes & Models](docs/models.md) · [Using Zhiyi](docs/using-zhiyi.md) · [Architecture](structure_map.md) · [Examples](examples/) · [All docs](#documentation)

![One unit from KP1 to KP4, with one gate block (real run, waiting sped up)](docs/demo/zhiyi-demo.gif)

---

## What it has produced

| Product | What it is | Size & build notes | Links |
|---|---|---|---|
| **Zhiyi `v0.2.0`** | Self-rebuilt three-tier harness core (Python, 0 runtime deps) | 14 Core units · `CC <= 6` · 853 blind cases · 20 E2E glue tests | [Architecture](structure_map.md) |
| **Zhiyimap** (`v2.1.0`) | Zero-LLM pre-work repository map & citation verifier (Python, Apache-2.0) | 10 units · 257 functions · ~4.1k LOC · 0 deps · 949 tests · ~$0.25 lightweight run | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyimap) · [PyPI](https://pypi.org/project/zhiyimap/) |
| **Zhiyilink** (`v0.2.3`) | Zero-LLM Spec ↔ Code drift checker (Rust, Apache-2.0) | 7 units · 105 functions · ~3.4k LOC · 4 Cargo deps · ~$2.51 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyilink) · [PyPI](https://pypi.org/project/zhiyilink/) |
| **Zhiyienv** (`v0.3.1`) | Zero-LLM, fail-closed env & config auditor (Python, Apache-2.0) | 9 units · 327 functions · ~4.2k LOC · 0 deps · 1,584 cases · ~$3.83 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyienv) · [PyPI](https://pypi.org/project/zhiyienv/) |
| **Zhiyimail** (`v0.1.0`) | Fail-closed local Gmail/IMAP guardrail (Rust core + Python CLI, Apache-2.0) | 7 units · 122 functions · ~2.2k LOC · 0 core deps · 26/26 E2E · ~$2–3 | [GitHub](https://github.com/Kai-Li-Solo-Dev/Zhiyimail) |

---

## 3 Ways to Use Zhiyi

| Mode | How it runs | Best for |
|---|---|---|
| **1. Host Agent Lightweight Gate** *(Zero-API / MCP)* | Run `zhiyi` CLI or `zhiyi mcp` inside **Antigravity / Gemini**, **Claude Code**, or **Cursor** (`guided` preset). Keep downstream roles in **zero-history subagents** (shared chat history is a burden). | Everyday work with strong models — zero extra API cost. |
| **2. All Cloud API** *(DeepSeek / OpenRouter)* | Dispatch roles via native `model_client` (`backend_type="api"`). | Low-cost batch runs and automated CI pipelines. |
| **3. Hybrid** *(Cloud + Local GPU `local_zone`)* | Cloud models for Architect & Auditor; local `llama-server` for single-function Code Builder (guarded by 3 compute invariants + `/apply-template`). | Local GPU owners wanting lower cost and privacy. |

Full setup, Zero-History rules, and `llama-server` flags: [`docs/models.md`](docs/models.md).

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
| [Quickstart & CLI Contract](docs/quickstart.md) | [3 Modes, Zero-History & Local GPU](docs/models.md) | [Benchmarks](benchmarks/) |
| [Daily Workflow & 3-Tool Ecosystem](docs/using-zhiyi.md) | [Architecture & 5 Invariants](structure_map.md) | [v0.2.0 Rebuild (-50% LOC)](docs/case-studies/v020-rebuild.md) · [Two Maintainers](docs/case-studies/two-maintainers.md) |
| [Examples](examples/) · [Comparison](docs/comparison.md) | [Why Zhiyi Exists](docs/origin-story.md) | [LoRA Data Concept](docs/lora-data-concept.md) · [CPT Template](docs/cpt-authoring-template.md) |

---

## License

- **Zhiyi:** Free for individuals, noncommercial use, and businesses under 100 people and US$1M revenue, including commercial products — [PolyForm Small Business 1.0.0](LICENSE). Larger companies: free 60-day evaluation, then **US$299 one-time, company-wide** (`v0.x` and `v1.x`) — [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md).
- **Your code is yours.** The license covers Zhiyi, not what you build with it.
- **Companion tools (`Zhiyimap`, `Zhiyilink`, `Zhiyienv`, `Zhiyimail`) & LoRA adapters:** Apache-2.0.
