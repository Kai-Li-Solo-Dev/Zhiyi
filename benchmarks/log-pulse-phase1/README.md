# Benchmark: `log-pulse` Phase 1 — Zhiyi vs. Plain Agent vs. Agent + Structure Map

> **English** | [繁體中文](README.zh-TW.md)

**Question**: Starting from the same detailed product brief, does the full Zhiyi pipeline produce better code than an AI coding agent working alone — and how much of any difference comes from the `structure-map` step versus the KP pipeline?

`log-pulse` is a three-language log diagnostic tool: Rust `parse_core` → Python `metrics_core` → TypeScript `view_core`. The brief ([`brief.md`](brief.md)) is already spec-level: it fixes every public signature, formula and boundary. So this run measures **execution against a precise spec**, not the ability to turn a vague request into one.

## Groups

| | A — Zhiyi | B — Plain agent | C — Agent + structure map |
|---|---|---|---|
| Code | [`examples/log-pulse/`](../../examples/log-pulse/) | [`baseline-b/`](baseline-b/) | [`baseline-c/`](baseline-c/) |
| Input | `brief.md` | `brief.md` | `brief.md` + A's [`structure_map.md`](../../examples/log-pulse/structure_map.md) |
| Process | Full Zhiyi: structure-map → KP1 → Architect → KP2a → KP2b → blind Builder → KP3 → KP4 | One fresh Claude agent | One fresh Claude agent, no KP pipeline |

Prompts for B and C are in [`prompts.md`](prompts.md). Neither could read Zhiyi files, the tests, or each other's work.

- **A vs. B**: does the whole Zhiyi system help?
- **A vs. C**: what does the KP pipeline add on top of the structure map?
- **C vs. B**: what does the structure map add?

## How Scoring Works

- **[`tests/`](tests/)** — 135 hard tests plus 6 `policy` tests, written **only from `brief.md`** and **before any group's code was seen**:
  - Rust `parse_core`: 43 + 2
  - Python `metrics_core`: 64 + 3, including 2 property-based tests (Hypothesis)
  - TypeScript `view_core`: 28 + 1
- Every group exposes the brief's exact signatures, so no adapters are needed.
- `policy` tests cover places where the brief is ambiguous or contradicts itself; they are reported separately and are not counted as bugs.
- Before scoring anyone, the tests were checked against a private reference implementation (all pass) and against a deliberately broken one (the relevant test fails).
- **Mutation score** uses the same AST mutator as the `sub-ledger` benchmark, with each group's **own** tests. It handles Python only, so it covers `metrics_core`.

**Test integrity**: the SHA-256 fingerprints of the test files were recorded at 04:45 (UTC+8) on 2026-12-10, before A, B or C code was opened ([`tests/SHA256SUMS.original`](tests/SHA256SUMS.original)). The three test files still match. `run_eval.sh` does not: after the hashes were recorded, its Rust loader was changed from `include!` to `#[path]`, because `include!` rejected group C's `//!` module docs. That was a harness bug; no test changed. The Python suite was also renamed from `test_metrics_core_conformance.py` to `metrics_core_conformance.py` so a plain `pytest` at the repo root does not collect it; its content and hash are unchanged.

## Results

| | A — Zhiyi | B — Plain agent | C — Agent + map |
|---|---|---|---|
| Hard tests (135) | **135** | **135** | **135** |
| Policy tests (6) | 4 | 6 | 6 |
| Flagged the brief's contradictions | **No** | Yes (10 items) | Yes (9 items) |
| `metrics_core` mutation score (own tests) | 74% (45/61) | **92% (72/78)** | 91% (61/67) |
| `metrics_core` average complexity (radon) | **C (12.3)** | B (5.4) | A (4.8) |
| Most complex function | `compute_service_metrics`: **18** | `_validate_entry`: 10 | 4 |
| Core size, non-blank non-comment lines (rs / py / ts) | 58 / 54 / 79 | 111 / 92 / 102 | 93 / 67 / 92 |
| Own tests (rs / py / ts) | 11 cases / 12 cases + 2 pytest / 15 cases + 1 node test | 12 / 57 / 14 | 13 / 55 / 10 |
| Effort | Pipeline + Maintainer (not measured here) | ~74k tokens, 21 tool calls, ~3.4 min | ~75k tokens, 14 tool calls, ~3.5 min |

## Findings

**1. Correctness is a three-way tie.** With a spec this precise, every group passed all 135 hard tests. Zhiyi's main value is unlikely to show up here; it should show up in phase 2 (changes) or with a vague starting request.

**2. A silently copied a self-contradiction in the brief.** The brief asks for an "exact nearest-rank" percentile and also gives `math.ceil(pct / 100 * n)`. In floating point, `7 / 100 * 100` is `7.000000000000001`, so `pct = 7, n = 100` picks the wrong rank. A implemented the formula literally. Neither the Architect nor the Auditor flagged it. B and C both found it unprompted, chose the exact integer form, and wrote a test for it. Both also listed every other ambiguity (Feb 30, `round()` on .5, `+200`, two different `service` rules) with the decision taken.

**3. A's `metrics_core` breaks Zhiyi's own complexity limit.** `docs/pipeline-spec.md` caps Python functions at 6 paths. radon measures `compute_service_metrics` at 18 and `percentile_ms` at 11, yet both passed KP3 and KP4. `compare紀錄.json` records "路數 4" for the unit. Either Zhiyi counts paths differently from radon, or the limit is not applied to the final assembled module. This matters because simple functions are Zhiyi's main maintainability claim.

**4. A's own tests are the weakest.** 12 cases for `metrics_core` kill 74% of mutants. B and C each wrote about 55 Python tests and kill 91–92%.

**5. The structure map added little here.** C ≈ B on every measure. The brief already contained what the structure map would normally contribute.

## Suggested Pipeline Fixes (Not Implemented Here)

1. **Spec lint before KP1 passes**: the Maintainer or Architect must list contradictions and ambiguities in `spec.md` and record a decision for each (B and C did this naturally). An empty list on a non-trivial spec should be suspicious.
2. **Enforce complexity on the final module**: run the same path counter used for the limit (or radon) on the assembled `core/*` at KP4, and fail if any function exceeds it.
3. **Cases per validation clause**: when a requirement enumerates invalid inputs (bool, negative, out of range, missing key), require at least one case each.

## Limits

- One run per group (n = 1).
- A's cost and time were not recorded in this run.
- Mutation testing covers Python only.
- A's team had seen the earlier `sub-ledger` benchmark but not these tests.
- The brief was spec-level, so this does not test the structure-map step's main job: turning a vague request into a precise spec. A follow-up run should start from a one-sentence request.

## Re-run

```bash
pip install -e ".[dev]" radon
bash benchmarks/log-pulse-phase1/run.sh
```

Needs `rustc` and Node 22+ (`--experimental-strip-types`).
