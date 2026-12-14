# Benchmarks

> **English** | [繁體中文](README.zh-TW.md)

## Benchmarks (Only Half of Zhiyi)

> **Important:** every benchmark below ran **with no human in the loop** — one request in, one build out. That measures the pipeline alone, which is only half of Zhiyi. The back-and-forth and the human stop described above — the part Zhiyi is built for — is not measured yet, and is the hardest part to benchmark fairly.

Same app-sized request ([`local-vault`](../benchmarks/local-vault-phase1/): a Markdown notes engine in Rust + TypeScript), scored by the same language-neutral test fixtures (showing run 2 with usage logged for B/D; run 1 is also in [`benchmarks/local-vault-phase1/`](../benchmarks/local-vault-phase1/)):

| | A — Zhiyi | A1 — Zhiyi, local LoRA rebuild | C — Opus + map | B — Plain Opus | D — Plain Haiku |
|---|---|---|---|---|---|
| Hard checks passed | 152 / 154 | **154 / 154** | **154 / 154** | 153 / 154 | **154 / 154** |
| Policy items | 48 / 51 | 48 / 51 | **51 / 51** | 51 / 51 | 49 / 51 |
| Lines of code (nloc) | **396** | 455 | 1,290 | 1,581 *(run 1: 2,416)* | 1,509 *(run 1: 1,510)* |
| Max cyclomatic complexity | **9** | 10 | 24 | 22 *(run 1: 28)* | 21 *(run 1: 15)* |
| Functions over CCN 10 | **0** | **0** | 7 | 8 *(run 1: 16)* | 12 *(run 1: 8)* |
| Functions over CCN 15 | **0** | **0** | 2 | 3 *(run 1: 8)* | 4 *(run 1: 0)* |
| Pipeline (Architect + Auditor + Builder) | 31 calls, ~110k tokens, $0.08 | 46 calls, $0.20 (Auditor and most Builder calls on local GPUs, $0) | — | — | — |
| Maintainer / agent session | ~360k new tokens, 29 min | ~289k new tokens, 47 min | **88k tokens, 5.2 min** | 108k tokens, 8.0 min | 140k tokens, 6.0 min |

*A1* ([`examples/local-vault-hybrid/`](../examples/local-vault-hybrid/)) is a later Zhiyi rebuild using the author's [Gemma 4 CPT-LoRA adapters](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA) for the Auditor and Builder (not stock Gemma), with DeepSeek for the Architect and the 3 hardest Rust functions. Its structure map was corrected after A's `<h7>` miss ("`h1`–`h6` only"), so it is a rebuild from a better map, not a same-start comparison.

**What this shows:**
- **The structure map transfers:** given *only* A's `structure_map.md`, a plain Opus agent (Group C) used fewer tokens than every other plain-agent run (88k vs. 108k–140k), wrote less code (1,290 nloc), and got a perfect score (154/154 hard, 51/51 policy).
- **The pipeline enforces the complexity ceiling:** Group A is ~1/3 of Group C's size (396 nloc, including its Rust CLI) and, with A1, the **only** groups with **0 functions over CCN 10** (Group C followed the map's layout, but nothing capped per-function complexity and its `render_markdown` hit CCN 24).
- **Honest trade-off:** pushing complexity down did not break correctness, though A's two misses came from its spec boundary (`<h7>` wasn't capped in the unit spec) and the Maintainer session still costs ~3× the pipeline's tokens. Rebuilding from the corrected map (A1) closed both misses while keeping the code small and flat. All four benchmarks, including earlier runs where Zhiyi lost, are in **[`benchmarks/`](../benchmarks/)**.

**Zhiyimap** ([`zhiyimap-phase1/`](zhiyimap-phase1/)): Zhiyi lightweight mode against three single agents given the same structure map, compared on code structure and on scans of three real repos. The 10 gated units stayed at CC ≤ 9 while the un-gated shell reached 50; a single agent given explicit rules still missed a real env conflict with all its own tests green.
