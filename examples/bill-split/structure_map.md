# bill-split Structure Map

## 1. Reference Structure
- **Reference Product**: **Splitwise / Spliit** (open-source group expense splitter; public Next.js/TS architecture).
- **Reference Layering**:
  1. **Expense Entry & Validation Layer**: validates payer, participants, and integer-cent amounts (avoiding floating-point penny drift).
  2. **Net Balance Aggregation Layer**: computes each person's net balance (`paid - owed`), distributing remainder cents deterministically.
  3. **Debt Simplification Layer**: greedily matches largest debtor with largest creditor to minimize transfer count.
  4. **UI/Persistence Layer**: web form + database storage.

## 2. Current Structure
- Fresh TypeScript project initialized via `zhiyi init-product` (`units/split_core/`).

## 3. Target Structure
- **Keep**: integer-cent math, deterministic remainder distribution, greedy minimum-transfer debt settlement.
- **Omit**: multi-currency FX, auth, and hosted DB — run natively with Node.js strip-types (`node cli.ts`).
- **Concrete Dry-Run Trace (entry-function granularity)**:
  - Input: `{"payer": "Alice", "amountCents": 1000, "participants": ["Alice", "Bob"]}`.
  - `normalizeExpense(exp)` -> strips names, verifies `amountCents > 0` integer, non-empty deduplicated sorted participants (~14 lines, <=4 branches).
  - `computeBalances(expenses)` -> sums `paid - share` per person in integer cents (remainder cents go 1 each to first sorted participants), returns sorted `Record<string, number>` -> `{"Alice": 500, "Bob": -500}` (~18 lines, <=5 branches).
  - `settleDebts(balances)` -> greedily pairs debtors (<0) with creditors (>0) in alphabetical order, returns `Array<{from: string, to: string, amountCents: number}>` -> `[{"from": "Bob", "to": "Alice", "amountCents": 500}]` (~18 lines, <=5 branches).

## 4. Units
1. split_core (lang: typescript | deps: none): Pure integer-cent expense validation, net balance calculation, and greedy debt settlement (zero I/O)
