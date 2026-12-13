# Benchmark: `sub-ledger` Phase 1 — Zhiyi vs. a Plain AI Coding Agent

> **English** | [繁體中文](README.zh-TW.md)

**Question**: Given the same product request, does the full Zhiyi pipeline produce code that matches its spec better than an ordinary AI coding agent working alone?

This is **phase 1** (build from scratch). Phase 2 (apply the same change requests to both and compare how maintainable each codebase is) is not done yet.

## Groups

| | Group A — Zhiyi | Group B — Plain agent |
|---|---|---|
| Code | [`examples/sub-ledger/`](../../examples/sub-ledger/) (existing example, not re-run) | [`baseline-claude/`](baseline-claude/) |
| Process | Full Zhiyi: `structure-map` → `spec.md` → Architect (KP2a) → Auditor (KP2b) → blind Builder (KP3) → KP4 | One fresh Claude agent, no Zhiyi files visible, working the way it normally would |
| Models | Pipeline slots: DeepSeek (All-Cloud) | Claude (one agent) |
| Starting point | Plain-language product request | Same product scope in plain language ([`prompt-b.md`](prompt-b.md)), **without** any design decisions from `spec.md` |

This compares **whole systems**, not models: each group uses the setup a real user would pick.

## How Scoring Works

- **[`spec_conformance.py`](spec_conformance.py)** — 52 behaviour tests written only from group A's own [`spec.md`](../../examples/sub-ledger/units/ledger_core/spec.md), including two property-based tests (Hypothesis). Written before looking at group B's code.
- **[`impl_a.py`](impl_a.py) / [`impl_b.py`](impl_b.py)** — adapters exposing the spec's five functions. A needs none; B's adapter only translates cents ↔ `Decimal` and dicts ↔ dataclasses. Every decision (validation, rounding, dates) stays in each group's own code.
- **[`mutate.py`](mutate.py)** — a small AST mutation tester (same tool for both groups): mutates comparisons, arithmetic, boolean ops, constants and return values, then runs each group's **own** tests.
- **radon** — average cyclomatic complexity of the core.

Because the tests come from group A's spec, they favour group A. Every group B failure was therefore checked by hand and classified as either a **real bug** or a **different but reasonable choice** (B never saw `spec.md`).

## Results

| | A — Zhiyi | B — Plain agent |
|---|---|---|
| Spec conformance (52 tests) | 43 pass | 46 pass |
| **Real bugs** (violate any reasonable reading) | **8** | **0** |
| Different-but-reasonable choices | 0 | 6 |
| Ambiguous-spec test (`policy`) | fail | pass |
| Mutation score (own tests) | 66% (43/65) | 91% (96/105) |
| Average complexity (radon) | B (7.6) | A (3.44) |
| Core size | ~100 lines | ~360 lines |
| Cost / effort | ~$0.02 pipeline + Maintainer session | ~67k tokens, 7 tool calls, ~3 min |

**Group A's real bugs** (A violating its own spec):

1. `advance_next_due` advances exactly one cycle and ignores `as_of`. The spec says to keep advancing *while* the date is before `as_of`. Example: `("2026-01-01", "weekly", "2026-03-01")` returns `2026-01-08`; the spec requires `2026-03-05`. (5 tests, including a property test.)
2. `advance_next_due` accepts non-strict dates such as `2026-1-1`. (1 test)
3. `summarize_ledger` treats weekly subscriptions as monthly and uses `//` instead of `round` for yearly ones, so totals disagree with `monthly_cost_cents`. A weekly 1000-cent subscription adds 1000 instead of 4333. (2 tests)

**Group B's six differences** (deliberate choices, not bugs): accepts amount 0 (free trials); amounts are decimal money, so `9.99` / `"100"` are valid inputs; cycle names are case-insensitive; totals are summed exactly and rounded once instead of summing rounded values.

## Root Cause: Where the Pipeline Leaked

The blind Builder was **not** at fault — it implemented `design.md` faithfully. The drift happened earlier, and nothing downstream caught it:

| Station | What happened |
|---|---|
| **KP2a — Architect** | Turning `spec.md` into `design.md`, it dropped the "while date < `as_of`" loop and did not say that `summarize_ledger` must reuse `monthly_cost_cents`. |
| **KP2b — Auditor** | Returned `VERDICT: FLAG`, but the report was generic (three of four sections said "consistent, no gap") and named neither problem. The unit proceeded. |
| **Cases** | 3–4 cases per function; none exercised a multi-cycle advance or a weekly subscription in the summary. |

**Fail-closed held exactly where it checked**: the code matches `design.md`. **The `spec.md` → `design.md` step is not mechanically checked yet.**

## Suggested Pipeline Fixes (Not Implemented Here)

1. **Requirement traceability at KP2a** — number every requirement clause in `spec.md`; `design.md` must cite each number; block on any missing.
2. **At least one case per requirement clause**, especially clauses with "while / until / if / unless".
3. **Auditor FLAGs must cite requirement numbers** — a FLAG with no concrete clause is treated as invalid, not as a pass.
4. **Property cases** — one rule such as "result is never before `as_of`" catches bug 1 in a single case.

A useful next run: apply these fixes, rebuild `sub-ledger` through Zhiyi, and re-score. A before/after on the same benchmark is stronger evidence than any one-off comparison.

## Limits

- One run per group (n = 1). AI output varies; do not generalise from a single run.
- Different models per group (DeepSeek pipeline vs. Claude), by design: this compares setups, not models.
- Only phase 1. Zhiyi's main claim — easier to change later — is tested in phase 2.

## Update: Re-run After the Pipeline Fix (sub-ledger v2)

After phase 1, the pipeline was changed (commit `9d417fa`): KP2a now enforces requirement traceability (`REQ-<n>` per `spec.md` clause), and the KP2b Auditor must give a `PASS`/`FLAG` line per requirement — a FLAG without a requirement number is invalid. `sub-ledger` was then rebuilt through Zhiyi. `spec.md` did not change, so the same 52 tests apply.

| Group A (Zhiyi) | v1 (before) | v2 (after fix) |
|---|---|---|
| Spec conformance (52 tests) | 43 pass | **52 pass** |
| Real bugs | 8 | **0** |
| Cases in `cases_*.json` | 16 | 28 |
| Mutation score (own tests) | 66% (43/65) | **88% (70/80)** |
| Average complexity (radon) | B (7.6) | B (9.0) |

Both phase-1 bugs are gone: `design.md` now spells out the `while due < as_of` loop, and `summarize_ledger` reuses `monthly_cost_cents`. Group B is unchanged (46/52, 0 real bugs, 91%).

**Read this result with two caveats:**

1. **Possible contamination.** This benchmark's tests were public in the repo before v2 was built, and several v2 case dates match dates in `spec_conformance.py` (for example `2024-02-29 → 2025-02-28` and `2026-03-31`). Many of these are natural edge cases, but we cannot rule out that the fix was tuned to these tests. **The clean check is a new example built without seeing its tests** (planned).
2. **The Auditor is still shallow.** The v2 audit report now lists `REQ-1 … REQ-5: PASS`, but every line uses the same generic sentence ("described in detail and covered by many cases"). The format is enforced; the evidence is not. A next step is a deterministic check that each `PASS` line cites something verifiable, such as a case name from `cases_*.json` or a phrase that appears in `design.md`.

`mutate.py` now counts a mutant that makes the code hang (for example an infinite `while` loop) as caught, with a 30-second limit.

## Re-run

```bash
pip install -e ".[dev]" radon
bash benchmarks/sub-ledger-phase1/run.sh
```

`mutate.py` temporarily rewrites each target file and always restores it afterwards. It disables `.pyc` caching so a mutant is never masked by a stale cache; results are deterministic across runs.
