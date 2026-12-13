# bill-split-cloud (TypeScript, all-cloud)

The same product as [`bill-split`](../bill-split/), a group expense splitter, rebuilt with **every Zhiyi role run by the `claude` CLI inside a cloud container**. There is no GPU, no local model and no API key. The map was rewritten first: it now starts with a **Usage** section and keeps a **Deliberately accepted** list.

What happened, step by step, and how it compares with the original: [`docs/case-studies/cloud-run-bill-split.md`](../../docs/case-studies/cloud-run-bill-split.md).

## Run

```bash
node examples/bill-split-cloud/cli.ts examples/bill-split-cloud/trip.json
node examples/bill-split-cloud/test_bill_split_cloud.ts
```

```
Balances:
Amy -400.00
Ben -1000.00
Xia +1000.00
Yan +400.00
Transfers (2):
Ben -> Xia 1000.00
Amy -> Yan 400.00
```

## What is here

| File | What it is |
|---|---|
| [`structure_map.md`](structure_map.md) | The map. It covers **§0 Usage** (who, when, with what, bounds, ranked values), the reference, the target with a dry-run, and **§3a Deliberately accepted** |
| [`acceptance.json`](acceptance.json) | A real-run acceptance case. It records the balances, transfers, the exact report text and the exit code of `node cli.ts trip.json` |
| [`units/split_core/`](units/split_core/) | The unit as Zhiyi built it: `spec.md`, the Architect's `design.md` and `cases_*.json` (9 functions, 180 cases), `audit_report.md` (KP2b PASS), the per-function run log `場.jsonl`, and the assembled `split_core.ts` |
| [`core/split_core.ts`](core/split_core.ts) | The assembled core (KP4), 172 lines, passes `tsc --strict` |
| [`cli.ts`](cli.ts) | The thin shell: file I/O and exit codes only, 18 lines |
| [`trip.json`](trip.json) | The trip from the map's dry-run: 4 people, 3 expenses |

## Differences from `bill-split`

- **Settlement**: the largest debtor pays the largest creditor, which is what the reference describes and what "minimum transfers" needs. The original pairs people in alphabetical order, which takes 3 transfers on this trip instead of 2.
- **Bounds from Usage**: at most 10,000 expenses, 100 people, and 1,000,000.00 per expense, defined once in `types.ts`. Every total stays exact.
- **A CLI and a real acceptance case**, instead of `{"ok": true}`.
- **Names are taken as typed.** `Amy` and `amy` are two people; see §3a for why this is accepted, not refused.
