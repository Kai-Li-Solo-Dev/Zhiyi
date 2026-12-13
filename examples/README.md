# Examples

> **English** | [繁體中文](README.zh-TW.md)

## Index

Every function in each `core/` was written by the blind Builder with zero hand edits, and each example ships its map, specs, test cases and audit reports.

| Example | Languages | Modeled on |
|---|---|---|
| [`mini-just`](../examples/mini-just/) — task runner planner | Rust + Python + TS | casey/just |
| [`local-vault`](../examples/local-vault/) — Markdown notes engine | Rust + TS | Obsidian-style vaults |
| [`focus-log`](../examples/focus-log/) — focus timer & worklog (local models) | Python | Timewarrior |
| [`bill-split`](../examples/bill-split/) — group expense splitter | TS | Splitwise / Spliit |
| [`bill-split-cloud`](../examples/bill-split-cloud/) — the same, rebuilt all-cloud with a Usage map ([case study](../docs/case-studies/cloud-run-bill-split.md)) | TS | Splitwise / Spliit |
| [`env-lint`](../examples/env-lint/) — `.env` linter | Go | dotenv-linter |
| [`semver-check`](../examples/semver-check/) — caret range matcher | Rust | dtolnay/semver |
| [`dogfood-precheck`](../examples/dogfood-precheck/) — Zhiyi rebuilding `precheck_all` (CC 59 → 4, 5 units) | Python | Exercism / pre-commit / lizard |
| [`dogfood-parse-map`](../examples/dogfood-parse-map/) — Zhiyi rebuilding `parse_structure_map` (CC 30 → 1) with two-checkpoint Overall Auditor | Python | Python stdlib (`configparser`, `graphlib`) |

`sub-ledger`, `log-pulse` and `mini-tokei` are benchmark subjects; see [`benchmarks/`](../benchmarks/). Supported unit languages: Python, TypeScript, Go, Rust and C.

## Real Examples Built End-to-End with Zhiyi

All examples below are everyday tools built from a clean clone of this repository following the **full Zhiyi workflow**:
1. **Maintainer (`skills/structure-map/SKILL.md`)**: studied a mature open-source peer product first (**Wallos** / **Timewarrior** / **Splitwise** / **dotenv-linter** / **dtolnay/semver**), aligned target layering side-by-side, and dry-ran one real input down to entry-function granularity.
2. **Architect (`skills/architect/SKILL.md`)**: received both `structure_map.md` and `spec.md`, produced `design.md` and `cases_*.json`, and passed KP2a `check-design`.
3. **Cold Auditor (KP2b)** & **Blind Code Builder (KP3)** & **KP4 `zhiyi build`**: every function in `core/*` was written by the blind builder (zero hand-edited lines) and verified against real toolchains (`python3`, `node`, `go`, `rustc`).

## Side-by-Side Comparison: All-Cloud vs. Hybrid Local

| Example | Peer Reference (`structure-map`) | Mode | Cold Auditor (KP2b) | Code Builder (KP3) | Verified Core | Pipeline API Cost* |
|---|---|---|---|---|---|---|
| **[`focus-log/`](focus-log/)** (Developer Local Focus Timer & Markdown Worklog) | **[Timewarrior](https://github.com/GothenburgBitFactory/timewarrior)** | **Python · Hybrid Local** | Local **Gemma 4 12B CPT-LoRA** (\$0) | Local **Gemma 4 E4B CPT-LoRA** (\$0) | **5/5 functions** (`core/timeline_core.py`) | **\$0.0041** |
| **[`bill-split/`](bill-split/)** (Group Expense Splitter & Debt Settlement) | **Splitwise / Spliit** | **TypeScript · All-Cloud** | DeepSeek (cloud) | DeepSeek (blind, Node.js `bwrap`) | **3/3 functions** (`core/split_core.ts`) | **~\$0.006** |
| **[`bill-split-cloud/`](bill-split-cloud/)** (same product, map with §0 Usage + §3a Deliberately accepted; [case study](../docs/case-studies/cloud-run-bill-split.md)) | **Splitwise / Spliit** | **TypeScript · All-Cloud, CLI on every role** | `claude -p` (cloud container) | `claude -p` (blind, Node.js `bwrap`) | **9/9 functions** (`core/split_core.ts`) | **\$0 metered** (subscription CLI) |
| **[`env-lint/`](env-lint/)** (`.env` Duplicate & `.env.example` Diff Linter) | **[dotenv-linter](https://github.com/dotenv-linter/dotenv-linter)** | **Go · All-Cloud** | DeepSeek (cloud) | DeepSeek (blind, `go run` `bwrap`) | **3/3 functions** (`core/env_core.go`) | **~\$0.006** |
| **[`semver-check/`](semver-check/)** (SemVer Caret Range Matcher) | **[dtolnay/semver](https://github.com/dtolnay/semver)** | **Rust · All-Cloud** | DeepSeek (cloud) | DeepSeek (blind, `rustc` `bwrap`) | **3/3 functions** (`core/semver_core.rs`) | **~\$0.006** |

*\*Pipeline API cost covers Zhiyi's bottom-layer `KP1 -> KP4` slots (Architect / Auditor / Builder). It excludes your Lead/Maintainer agent session (e.g., Gemini, Claude Code, or Codex), which typically uses an estimated **~20k–50k total tokens (~15–25 tool turns)** for a clean 3–5 function unit — with zero tokens spent hand-writing core unit code.*

**Benchmark subjects**: `sub-ledger`, `log-pulse` and `mini-tokei` also live under `examples/`, but they are used as subjects of head-to-head comparisons against plain AI agents rather than as showcase examples. Results, including where Zhiyi lost, are in **[`benchmarks/`](../benchmarks/)** (`mini-tokei` in progress).

## Try Them Locally (Zero External Dependencies)

```bash
# Local Developer Focus Timer (http://127.0.0.1:8788)
python3 examples/focus-log/app.py
```

Run all 4 test suites:

```bash
pytest -q examples/focus-log
node examples/bill-split/test_bill_split.ts
node examples/bill-split-cloud/test_bill_split_cloud.ts
(cd examples/env-lint && go test ./...)
rustc --edition 2021 --test examples/semver-check/main.rs -o /tmp/test_semver_check && /tmp/test_semver_check
```
