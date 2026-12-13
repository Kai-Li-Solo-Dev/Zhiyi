[PASS] kp-audit split_core (44.8s)

# Audit: split_core

## 0. Spec self-contradictions and precision traps
I found no contradictions in spec.md.
- **Integer math:** `Math.floor(amountCents / n)` and `amountCents % n` work on integers ≤ 10⁸, so both are exact.
- **Range:** the largest balance is 10⁴ × 10⁸ = 10¹² = `MAX_BALANCE_CENTS`. A sum over ≤ 100 keys is ≤ 10¹⁴, well under 2⁵³. `formatCents(10¹²)` uses `Math.floor(abs/100)` and `abs % 100`, which are exact.
- **Tie-breaking:** defined in REQ-3 as default `.sort()` order. The design rebuilds `work` with `Object.keys(...).sort()`, so integer-like keys (which JavaScript lists first) cannot affect tie order. Their effect on report order is accepted by the Human Owner (§3a).
- **Boundaries:** inclusive and explicit: `1..MAX_AMOUNT_CENTS`, `1..MAX_EXPENSES`, `≤ MAX_PEOPLE`, `|v| ≤ MAX_BALANCE_CENTS`.
- **Negative zero:** cannot occur. Balances start at `0` and only integers are added or subtracted. `formatCents` also handles `cents === 0` first.

## 1. Field / naming / spec drift
- `Expense`, `Transfer` and the 4 constants match across structure_map, spec and design. `BalanceEntry` is an internal helper type, which the spec allows.
- The error messages in the design match the expected messages in every cases file.
- `structure_map` §3, the spec and the design describe the same check order and the same 3 output keys.

## 2. Redundancy / over-engineering
- `normalizeExpenses` cases repeat most `normalizeRecord` cases, and `settleDebts` cases repeat the `validateBalances` cases. Both are reasonable integration coverage of the delegation, so I am not flagging them.
- There is no extra logic beyond the spec.

## 3. Business logic
- **Loop termination:** each iteration sets `amount = min(-d.cents, c.cents)`, which zeroes at least one entry. The loop exits when there is no debtor, and the `c === null` guard is defensive only. At most `work.length - 1` iterations.
- **Delegation:**
  - `normalizeExpenses → normalizeRecord → normalizeName`
  - `settleDebts → validateBalances / pickLargest`
  - `formatReport → formatCents`
  
  Each is stated as "call the sibling, do not re-implement".
- **No mutation:** `work` is built from new objects. `pickLargest` returns references into `work`, not into `balances`.
- **Rounding:** "first `rem` participants" relies on participants being pre-sorted by `normalizeRecord`, which REQ-2's "given normalized expenses" precondition covers.
- **`__proto__`:** handled correctly by `Object.fromEntries` and by counting people with a `Set`.

I checked these expected values by hand and they are correct:
- remainder 2 → `{A:3, B:-2, C:-1}`
- base 0 → `{A:-1, B:0, C:0, X:1}`
- case-sensitive names → `{B:-2, a:-2, b:4}`
- `MAX_AMOUNT_CENTS` split 3 ways → `66666666 / -33333333 / -33333333`
- multi-step settle → `A→D 30, B→C 10, B→D 10`
- uppercase-before-lowercase tie → `B` before `a`
- `10000000000000.5` is representable as a double and is not an integer

## 4. Edge-case test coverage
Every validation branch, error message and check order has a case:
- type, missing, null, boolean, string and array for each field
- min, max and max+1 for amounts
- 100 and 101 people
- `|v|` at 10¹² and 10¹² + 1, in both signs
- positive and negative non-zero sums
- debtor and creditor ties
- zero entries
- empty inputs

Not covered by cases, by Human Owner decision (KP2b round 2): the 10,000 / 10,001 expense boundary and non-mutation of the input. The design pins both, with a single `raw.length > MAX_EXPENSES` check and a separate `work` array.

Two minor observations, neither a flag:
- `validateBalances` returns `undefined`, but its cases expect `null`. This depends on the harness treating JSON `null` as `undefined` for a `void` return. Please confirm that convention.
- `computeBalances` "multiple expenses accumulate" and the 100-key `settleDebts` case are truncated in the summary, so I could not fully check them. The visible parts are consistent with the expected values.

## 5. Requirement-by-requirement audit
REQ-1: PASS - Not-array, 0/>MAX_EXPENSES length, plain-object, payer, amountCents and participants checks are all in design, in order (`normalizeRecord`, then `normalizeName`). Trimming, dedupe after trim, default `.sort()`, ignoring extra keys, case sensitivity and the people count over payers + participants through one `Set` are all specified and covered by cases (100 accepted, 101 refused, counted across expenses, record errors before the people count). The 10,001 boundary is excluded from cases by Human Owner decision and pinned in design.
REQ-2: PASS - `base` = floor, `rem` = %, the first `rem` sorted participants owe `base+1`, the payer is credited, everyone is included even at 0 (cases "people ending at 0", "base 0"), keys come from `Object.fromEntries` in sorted order, and `__proto__` is an own key. Integer-like key order is accepted by the Human Owner.
REQ-3: PASS - `validateBalances` checks people count, then integer, then range, then sum, each tested along with its ordering. The loop picks largest debtor and largest creditor with earliest-name ties (strict `>` in `pickLargest`, with debtor, creditor and post-reduction tie cases), uses `min(debt, credit)`, stops when no debtor remains, and never picks zero entries. Non-mutation is pinned in design and checked by acceptance, per the Human Owner.
REQ-4: PASS - The `Balances:` header, object key order without re-sorting (case `{"B":1,"A":-1}`), `+`/`-`/`0.00` signs, two-digit cents padding, `Transfers (<count>):`, unsigned transfer amounts, `\n` joins and the trailing `\n` are all in design and tested (empty, zero, padding, order, and the dry-run report).

VERDICT: PASS

---
Next: `zhiyi build-unit examples/bill-split-cloud/units/split_core`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
