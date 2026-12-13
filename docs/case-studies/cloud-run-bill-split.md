# Cloud run: rebuilding bill-split with every role on a CLI (2026-12-11)

> **English** | [繁體中文](cloud-run-bill-split.zh-TW.md)

**What we tried:** use Zhiyi end to end in a fully cloud setup: a Claude Code cloud container, no GPU, no local model, no API key, and a network allowlist. Every role (Architect, Spec Auditor, Builder, Overall Auditor) ran on the `claude` CLI. The job was to rebuild [`examples/bill-split`](../../examples/bill-split/) from its map.

**Where it got to:** KP1–KP4 passed, and a real-run acceptance checks the exact report that `node cli.ts trip.json` prints. The result sits next to the original as [`examples/bill-split-cloud`](../../examples/bill-split-cloud/); every file named below is there. The bigger outcome was two gaps in the *structure map*: it had no Usage section, and no way to say "accepted on purpose". Both are now tracked in [#104](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/104).

## 1. Setting up the environment

Setup was where most of the friction was, and none of it came from the pipeline logic.

| Problem | What we did |
|---|---|
| No `bwrap`, so the KP2a/KP3/KP4 sandbox could not run | `apt-get install bubblewrap`; it works in this container |
| DeepSeek host blocked by the network policy | Used the `claude` CLI that the container already has |
| Choosing a model meant hand-editing `[models.*]`; the default was the author's local proxy | `zhiyi models use claude-cli` (added in #103) |
| Node 22 cannot run TypeScript under the sandbox's 2 GB memory limit | Installed Node 24 (CI already uses 24). `zhiyi doctor` now warns about it |

## 2. First attempt on the original map

The Architect designed 4 functions and 83 cases. The cold audit (KP2b) then FLAGged twice:

1. **Overflow was undefined.** Nothing said what happens once balances pass `Number.MAX_SAFE_INTEGER`. The human chose "throw".
2. **The overflow rule I wrote into the spec depended on summation order**, so `settleDebts` rejected valid `computeBalances` output. Whitespace-only names and the meaning of "sorted" were also open.

**Human stop:** turn on the Overall Auditor, go back to the map, and ask what the tool is for and whether the problem is under-definition or a real gap. `zhiyi gate map` FLAGged the original map:

- **Real gap:** the map's own reference says "largest debtor pays largest creditor, to minimize transfers", but its dry-run and the spec pair people **alphabetically**. On the trip in `trip.json` that takes 3 transfers instead of 2. The unit audit cannot see this, because it only checks design against spec.
- **Real gap:** the Target says `node cli.ts`, but no unit owns the CLI. `acceptance.json` was `{"ok": true}` and checked nothing.
- **Under-defined:** remainder cents, zero balances, names.
- **No input domain:** the overflow question existed only because the map never said how big the inputs are.

**Human:** what is missing is *who uses it, in what situation, with what*. With that written down, the map and the spec can be checked against it.

## 3. Rewriting the map: §0 Usage, then §3a Deliberately accepted

[`structure_map.md`](../../examples/bill-split-cloud/structure_map.md) now opens with Usage:
- **Who and when:** friends settling up once after a trip or a month.
- **With what:** `node cli.ts expenses.json`, then phone payments.
- **Bounds:** ≤ 10,000 expenses, ≤ 100 people, ≤ 1,000,000.00 per expense.
- **Ranked values:** correct to the cent, fail loudly, few transfers, repeatable.

The settlement rule, the bounds (one owner in `types.ts`), the CLI and a real acceptance case all followed from Usage.

`gate map` then ran 8 times on the new map:

| Runs | Findings | Outcome |
|---|---|---|
| 1–2 | Empty participant lists, malformed records, a bound for balances, the exact report text in acceptance | Fixed: real gaps, answered by Usage |
| 3 | Bounds written in two places; `Amy` and `amy` | Bounds moved to one owner |
| 4–7 | Control characters, `->`, U+2028, bidi, NFC order, names that look like amounts, duplicates inside one expense | Each rule opened a new edge |
| 8 | — | **PASS** |

**Human stop:** the auditor is useful and also a risk. It measures against *perfect*, not against *fits this situation*. The aim is a tool that stays maintainable, and what is acceptable for a situation is a wide range. So the name rules from runs 3–7 were removed. A new section, **§3a Deliberately accepted**, lists each case that was considered and accepted, with its reason. Each such case stays visible to the people reading the report; for example, `Amy` and `amy` show up as two lines. The map that passed was **shorter** than the one before it.

## 4. The pipeline from scratch

| Step | Result | Time |
|---|---|---|
| KP1 check-prep | PASS | seconds |
| Architect | 9 functions, 137 cases → 180 after one `--only` round | 5m04s + 2m17s |
| KP2a check-design + TypeScript precheck | PASS | seconds |
| KP2b cold audit | FLAG, FLAG, PASS. Round 1: a spec wording issue ("no imports" vs. `types.ts`) plus missing cases. Round 2: three items the human accepted under §3a | ~1 min each |
| KP3 blind Builder | 9 of 9 passed on the first try, each `claude -p` call took 2–4 s | 41s |
| KP4 assemble | [`core/split_core.ts`](../../examples/bill-split-cloud/core/split_core.ts), 172 lines, passes `tsc --strict` | seconds |
| Thin shell + real run | [`cli.ts`](../../examples/bill-split-cloud/cli.ts), 18 lines; [`acceptance.json`](../../examples/bill-split-cloud/acceptance.json) matches on all 5 fields | — |

**Cost:** $0 metered. Command mode cannot count subscription tokens. The final unit's [`usage.jsonl`](../../examples/bill-split-cloud/units/split_core/usage.jsonl) records 14 calls (Architect 2, Auditor 3, Builder 9) and 634 s of model time. Before that came the first attempt (2 Architect and 2 Auditor calls) and 9 `gate map` runs.

**Wall time:** about 16:45–18:25 (UTC+8). Most of it was discussion between steps, not model time.

## 5. Compared with the original

| | [`bill-split`](../../examples/bill-split/) | [`bill-split-cloud`](../../examples/bill-split-cloud/) |
|---|---|---|
| Models | DeepSeek API | `claude` CLI on every role, cloud container |
| Map | Reference, target, dry-run | Adds **§0 Usage** and **§3a Deliberately accepted** |
| Settlement | Alphabetical (3 transfers on the trip) | Largest-first (2 transfers) |
| Bounds | None | From Usage, one owner in `types.ts` |
| CLI | None | `cli.ts`, I/O only |
| Acceptance | `{"ok": true}` | Exact report text and exit code from a real run |
| Size | 3 functions | 9 functions, 180 cases, 172 lines |
| Type check | `RawExpense \| None` (a Python-ism, which `tsc` rejects) | `tsc --strict` passes |

## 6. Harness problems found

| Problem | Status |
|---|---|
| Default Architect/Builder endpoint was the author's local proxy (`127.0.0.1:8789`) | Fixed in #103 (stops and points at `zhiyi models`) |
| A slot that named its own key could be sent another provider's key | Fixed in #103 |
| zh-TW `init-unit` wrote `writer: gemma4` (the author's GPU preset) | Fixed in #103 |
| `zhiyi architect` notes containing an apostrophe failed ("No closing quotation") | Fixed in the same change as this case study |
| Node 22 cannot run TypeScript under the sandbox memory limit; `doctor` does not say so | Fixed: `doctor` warns when Node is older than 24 |
| `doctor` suggests `--slot scout`, which `zhiyi models` does not accept | Fixed: `doctor` checks the optional `gate` slot instead; Scout runs its own local helper |
| Maps have no Usage section and no "accepted on purpose" list; auditors push toward perfect | [#104](https://github.com/Kai-Li-Solo-Dev/Zhiyi/issues/104) |

## What this run showed

- **Usage is the scale.** Without it, every boundary is a guess, and the auditors dig deeper one level at a time.
- **Balance between roles.** The Overall Auditor caught the drift that no unit-level check could see. Left alone, its standard of *perfect* would also have kept growing the map. The human decides what is necessary and what is accepted, and §3a writes that decision down.
- **Re-fitting matters as much as the gates.** Every problem in setup was about the environment. Making each environment-dependent part a swappable part with presets, as `zhiyi models` does for models, is the direction tracked in #104.
