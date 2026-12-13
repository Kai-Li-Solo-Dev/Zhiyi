# Benchmark: `local-vault` Phase 1 — Zhiyi vs. Plain Agents (Rust + TypeScript)

> **Status: complete for phase 1.** All four groups are scored (A once, C once, and B/D twice: an original run and a rerun with usage logged). A later Zhiyi rebuild on local models, **A1**, is reported in its own section below.

**Question**: Starting from the same app-sized request — a local-first Markdown notes engine, Rust core + TypeScript graph/search ([`prompt.md`](prompt.md)) — how does the full Zhiyi pipeline compare with AI coding agents working alone?

## Groups

| | A — Zhiyi | B — Plain agent (Opus) | C — Agent + structure map | D — Plain agent (Haiku) |
|---|---|---|---|---|
| Code | [`examples/local-vault/`](../../examples/local-vault/) | run 1 [`baseline-b/`](baseline-b/), run 2 [`baseline-b2/`](baseline-b2/) | [`baseline-c/`](baseline-c/) | run 1 [`baseline-d/`](baseline-d/), run 2 [`baseline-d2/`](baseline-d2/) |
| Input | `prompt.md` | `prompt.md` | `prompt.md` + A's `structure_map.md` | `prompt.md` |
| Models | Maintainer: Gemini 4 Neon; Architect/Auditor: `deepseek-chat`; Builder: `deepseek-v4.1-flash-1017` | Claude Opus 5.5, one fresh agent | Claude Opus 5.5, one fresh agent | Claude Haiku 5.5, one fresh agent |

B and D could not read Zhiyi files, the tests, or each other's work. Run 2 used a fresh agent per group with the same `prompt.md`, each confined to an empty directory. C got the same `prompt.md` plus a copy of A's `structure_map.md` (the only file in its directory) and was told to follow it; it never saw A's code, units or cases.

## How Scoring Works

Each group designed its own API, so the tests are **language-neutral JSON fixtures** ([`tests/fixtures.json`](tests/fixtures.json)) plus one thin adapter per group ([`tests/adapters/`](tests/adapters/)). Each adapter calls the group's **own** Rust and TypeScript functions and only translates formats. For the vault suite, A's adapter uses A's own `rust_cli scan` → A's own TS functions, exactly as A's `test_local_vault.ts` wires them.

| Suite | Cases | Expected answers from |
|---|---|---|
| `render` | 80 Markdown docs (+ language-class checks) | `markdown-it-py` in CommonMark mode with `html=False` |
| `wikirender` | 5 | hand-written (visible text only) |
| `extract` | 18 | hand-written |
| `rename` | 7 | hand-written |
| `vault` | 2 vaults, 62 checks | computed from the fixture notes |

`policy` items cover conventions the request does not fix (e.g. intraword `*`, `<ol start>`, numeric-only tags) and are reported separately, not counted as bugs.

Run: `cd tests && python3 check.py python3 adapters/adapter_a.py` (or `_a1`, `_b`, `_b2`, `_c`, `_d`, `_d2`). Needs `rustc`, `cargo` (offline) and Node ≥ 22.

**Test integrity**: fixtures, generator, checker and reference adapter are fingerprinted in [`tests/SHA256SUMS`](tests/SHA256SUMS); all still match.
**Disclosed fixture fix (v1 → v2, before any group was scored)**: v1 rendered with raw HTML enabled and contained adjacent lists of the same type, which made a few expectations depend on CommonMark corner cases the request never asked for. v2 uses `html=False` and avoids those cases. v1 is kept as [`tests/fixtures.v1.json`](tests/fixtures.v1.json) / [`tests/SHA256SUMS.v1`](tests/SHA256SUMS.v1).

## Results

| | A — Zhiyi | B run 1 (Opus) | B run 2 (Opus) | C — Opus + map | D run 1 (Haiku) | D run 2 (Haiku) |
|---|---|---|---|---|---|---|
| `render` (hard) | 77/78 | 77/78 | 77/78 | **78/78** | **78/78** | **78/78** |
| `wikirender` | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| `extract` | 15/15 | 15/15 | 15/15 | 15/15 | 15/15 | 15/15 |
| `rename` | 7/7 | 7/7 | 7/7 | 7/7 | 7/7 | 7/7 |
| `vault` (hard) | 48/49 | **49/49** | **49/49** | **49/49** | **49/49** | **49/49** |
| policy items | 48/51 | 51/51 | 51/51 | **51/51** | 51/51 | 49/51 |

**What each group got wrong**

- **A**: `####### seven` renders as `<h7>` (the request limits headings to `#`–`######`; `<h7>` is not valid HTML). Vault `outgoing` also lists an unresolved link (`missing page`) — the request does not say whether outgoing links exclude broken ones, so this one is debatable. Policy: intraword `2 * 3 * 4` becomes emphasis, `<ol start="3">` is dropped, numeric-only tags (`#2026`) are kept.
- **B (both runs)**: `#notheading here` renders the tag as a `<span class="tag">`. This is a design choice (tags styled in HTML), not a crash, but it differs from the expected plain paragraph. Both Opus runs made the same choice.
- **C**: none. It used A's unit layout and function names, and its own code passes A's two misses.
- **D run 1**: none. **D run 2**: no hard failures; policy misses intraword `*` and `<ol start>` (same two as A).

## Size and Complexity (lizard, non-test files)

| | A — Zhiyi | B run 1 | B run 2 | C — Opus + map | D run 1 | D run 2 |
|---|---|---|---|---|---|---|
| Lines of code (nloc) | **396** | 2,416 | 1,581 | 1,290 | 1,510 | 1,509 |
| Functions | 29 | 204 | 136 | 115 | 111 | 127 |
| Max cyclomatic complexity | **9** | 28 | 22 | 24 | 15 | 21 |
| Functions over CCN 10 | **0** | 16 | 8 | 7 | 8 | 12 |
| Functions over CCN 15 | **0** | 8 | 3 | 2 | 0 | 4 |

How this was measured: A = `core/` + the non-test part of `rust_cli.rs`; others = all `.rs`/`.ts` files whose path does not contain `test`. Rust inline `#[cfg(test)]` modules are still counted for B/C/D (roughly 220–350 raw lines each; A has none), so their real production size is somewhat smaller than shown. A's integration layer is also thinner: its end-to-end runner lives in the test file, while B/C/D ship a separate CLI/driver.

*Corrections*: an earlier version of this table labelled lizard's default warning count (CCN > 15) as "over CCN 10", and counted only A's `core/` (290 nloc) without its Rust CLI. Both are fixed above.

## Cost

| Group | Usage |
|---|---|
| A — Zhiyi pipeline (Architect + Auditor + Builder), from `units/*/usage.jsonl` | 31 calls, 109,634 tokens, **$0.08** |
| A — Maintainer (Gemini 4 Neon), from session log | ~360k new tokens, 29 min |
| B run 2 — Claude Opus 5.5 | 108,183 tokens, 24 tool calls, 8.0 min |
| C — Claude Opus 5.5 + A's map | 88,415 tokens, 19 tool calls, 5.2 min |
| D run 2 — Claude Haiku 5.5 | 140,216 tokens, 19 tool calls, 6.0 min |
| B run 1 / D run 1 | not logged |

B, C and D figures are the agent tool's own total token count; it is not split into input and output, so no dollar figure is given for them, and they are not directly comparable with A's per-call API logs.

## Caveats

- **Zhiyi changed during A's run**: the Maintainer fixed two Zhiyi bugs mid-run (`strip_code_fence()` truncating literal triple backticks; `max_tokens` raised to 8192). A therefore used a slightly newer Zhiyi than it started with.
- A has one run; B and D have two. Between runs, Opus's code shrank from 2,416 to 1,581 lines while its scores stayed identical; Haiku's size stayed the same while its complexity rose.

## Group A1 — Zhiyi Rebuild on Local Models (added later)

[`examples/local-vault-hybrid/`](../../examples/local-vault-hybrid/) is a second Zhiyi build of the same `prompt.md`, run after the results above were known. It uses the same layout and API as A, so it is scored with A's adapter ([`tests/adapters/adapter_a1.py`](tests/adapters/adapter_a1.py)).

| Role | Model | Calls | Cost |
|---|---|---|---|
| Architect | DeepSeek V4.1 1017 (cloud) | 3 | $0.1406 |
| Auditor | Gemma 4 12B CPT-LoRA, local (RTX 3060 12 GB) | 13 | $0 |
| Builder | Gemma 4 E4B CPT-LoRA, local (RTX 2060 6 GB) | 16 | $0 |
| Builder fallback (3 hardest Rust functions) | DeepSeek V4.1 1017 (cloud) | 14 | $0.0606 |
| **Pipeline total** (from `units/*/usage.jsonl`) | | **46** | **$0.2011** |
| Maintainer | Gemini 4 Neon, from session log | 127 | ~289k new tokens, 47 min |

| | A | A1 | C |
|---|---|---|---|
| `render` (hard) | 77/78 | **78/78** | 78/78 |
| `vault` (hard) | 48/49 | **49/49** | 49/49 |
| `wikirender` / `extract` / `rename` | all pass | all pass | all pass |
| policy items | 48/51 | 48/51 | 51/51 |
| Lines of code (nloc, incl. Rust CLI) | 396 | 455 | 1,290 |
| Max cyclomatic complexity | 9 | 10 | 24 |
| Functions over CCN 10 | 0 | **0** | 7 |

A1 fixes both of A's hard misses. Its three policy misses are the same as A's: intraword `2 * 3 * 4` becomes emphasis, `<ol start="3">` is dropped, and numeric-only tags (`#2026`) are kept.

**Not a same-start comparison.** A1's structure map adds "ATX headings `h1`–`h6` only", which A's map did not have, and A1 was built after A's `<h7>` miss was published here. So A1 shows a second rebuild with a corrected map, which is how Zhiyi is meant to be used (the map is the source; code is rebuilt). It does not show that local models beat the cloud setup from the same starting point.

**The local models are fine-tuned, not stock.** Both local slots use the author's [Gemma 4 CPT-LoRA adapters](https://huggingface.co/Kai-li-dev/Zhiyi-Gemma4-CPT-LoRA) (continued pretraining for Zhiyi's roles). In the author's runs, untrained Gemma 4 got caught in thinking loops and did not follow the role formats reliably, so these results should not be read as what stock local models achieve.

## Takeaways

- **Correctness is essentially tied.** Every group passes nearly every hard check; C (Opus + A's structure map) is the only group with a perfect score on everything, including policy items.
- **The structure map transfers.** Given only A's map, a plain Opus agent used fewer tokens than the other plain-agent runs (88k vs. 108k–140k), wrote less code than any of them, and avoided A's two misses. Most of the design value here sits in the map, which the Maintainer writes with the human.
- **The pipeline adds the size and complexity discipline.** A is still about a third of C's size and the only group with no function over CCN 10. C followed the map's layout, but nothing enforced the per-function limits, and its `render_markdown` reached CCN 24.
- **Zhiyi's misses come from its spec boundary.** Its cases only cover what the unit spec spells out. `<h7>` slipped through because "at most six `#`" never made it into the unit spec, while C, reading the whole request directly, handled it.
- **A rebuild from a corrected map closes the gap.** A1, built mostly on local GPUs for $0.20 of cloud calls, passes every hard check while staying as small and flat as A.
