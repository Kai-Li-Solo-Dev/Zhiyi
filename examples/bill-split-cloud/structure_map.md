# bill-split Structure Map

## 0. Usage
- **U1 Who / when**: a group of friends, roommates or travel companions (typically 2–20 people). One person keeps the expense list and settles up once, at the end of a trip or a month.
- **U2 With what**: in a terminal, `node cli.ts expenses.json`. The input is a JSON array of expenses `{payer, amountCents, participants}`. The output is a plain-text report of each person's balance and the list of transfers. People read the list and then send the money by hand with a phone payment app.
- **U3 Scale and bounds**:
  - At most 10,000 expenses per run, and at most 100 distinct people. The typical group is ≤ 20; the limit is a generous margin.
  - Each expense is 1 cent to 1,000,000.00 (100,000,000 cents), in one currency.
  - These bounds keep every total ≤ 10¹² cents, far inside `Number.MAX_SAFE_INTEGER` (≈ 9 × 10¹⁵), so no step can lose precision.
- **U4 What they value (ranked)**:
  1. **Correct to the cent**: cents never appear or vanish.
  2. **Fail loudly**: bad input is refused with a clear message, never turned into a wrong result.
  3. **Few transfers**: each transfer is a manual phone payment.
  4. **Repeatable**: the same file always gives the same report, so anyone in the group can re-run it and check.
- **U5 Out of scope**: currencies and FX, unequal or percentage splits, accounts and login, storage, any web UI.

## 1. Reference Structure
- **Reference product**: Splitwise / Spliit (group expense splitters).
- **Reference layering**:
  1. **Expense entry and validation**: payer, participants, integer-cent amounts (no floating-point drift).
  2. **Net balance aggregation**: each person's `paid − owed`, with remainder cents assigned deterministically.
  3. **Debt simplification**: repeatedly match the largest debtor with the largest creditor, to keep the number of transfers small.
  4. **UI and persistence**: web forms and a database. Not kept (U5).

## 2. Current Structure
- A fresh TypeScript product from `zhiyi init-product`. There is no implementation yet.

## 3. Target Structure
- **Core unit `split_core`** (pure, zero I/O): layers 1–3 of the reference, plus the text report.
  - **One owner for the U3 bounds**: `types.ts` defines `MAX_EXPENSES = 10000`, `MAX_AMOUNT_CENTS = 100000000`, `MAX_PEOPLE = 100` and `MAX_BALANCE_CENTS = MAX_EXPENSES * MAX_AMOUNT_CENTS` (10¹²). Every check below uses these constants, never a literal.
  - `normalizeExpenses(raw)` (layer 1, U3, U4-2):
    - Refuse anything outside U3: not an array, 0 or more than 10,000 expenses, an amount that is not an integer in 1..100,000,000, or more than 100 distinct people.
    - Refuse a malformed record (U4-2): not a plain object; `payer` not a string; `participants` not an array, empty, or holding a non-string. Unknown extra keys are ignored.
    - Trim names, and refuse a name that is empty after trimming, so every expense has at least one participant. Beyond that, names are taken as typed (see Deliberately accepted).
    - Deduplicate participants and sort them with JavaScript's default `.sort()` (UTF-16 order; U4-4: no locale, so every machine gives the same result).
  - `computeBalances(expenses)` (layer 2, U4-1, U4-4):
    - Exact integer cents. For each expense with `n` participants, the first `amount % n` participants in sorted order pay one extra cent.
    - Every person who appears as a payer or participant is in the result, including those at 0. Keys are in `.sort()` order.
  - `settleDebts(balances)` (layer 3, U4-3, U4-4):
    - Repeatedly pay from the person who owes the most to the person who is owed the most.
    - Ties are broken by name in `.sort()` order.
    - Refuse a map with more than 100 people, a value that is not an integer, a value with |v| > 10¹² (the largest balance the U3 bounds allow), or values that do not sum to 0. Under these limits the sum is exact in any order.
    - People at 0 produce no transfer.
  - `formatReport(balances, transfers)` (U2): the exact text the CLI prints, lines joined with `\n` and ending with `\n`:
    - `Balances:`, then one line per person in key order: `<name> <amount>`. The amount is `+12.34` when positive, `-12.34` when negative, and `0.00` when zero.
    - `Transfers (<count>):`, then one line per transfer in order: `<from> -> <to> <amount>`, with the amount unsigned (`12.34`).
- **Thin shell `cli.ts`** (registered `[guard].shell`, I/O only, no rules):
  - Reads the file named on the command line, `JSON.parse`s it, calls `normalizeExpenses → computeBalances → settleDebts → formatReport`, and prints the report.
  - On any error it prints `error: <message>` to stderr and exits with 1. With no file argument it prints a usage line and exits with 2.
- **Dry-run (U1–U4, the trip in `acceptance.json`)**:
  - Expenses:
    - Xia pays 1200.00 for the hotel, for Amy, Ben and Xia.
    - Yan pays 800.00 for train tickets, for Ben and Yan.
    - Xia pays 200.00 for a taxi, for Ben only.
  - `computeBalances` → `{Amy: -40000, Ben: -100000, Xia: 100000, Yan: 40000}`.
  - `settleDebts` → `[Ben→Xia 100000, Amy→Yan 40000]`: 2 transfers. Pairing in alphabetical order would need 3 (Amy→Xia, Ben→Xia, Ben→Yan), which is why largest-first is the rule (U4-3).
  - `cli.ts trip.json` prints the report below and exits with 0:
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
  - Every function fits in ≤ 25 lines and ≤ 6 branches.

## 3a. Deliberately accepted (wide on purpose)
The goal is a tool that fits U1–U4 and stays small, not one that is perfect against any input. These cases were considered and are accepted as they are. Each one stays visible to the people who use the report, so they can catch it themselves:
- **Names are compared exactly as typed** after trimming. `Amy` and `amy` are two people, and both appear in the report, so the group sees the typo. There is no Unicode normalization.
- **A person listed twice in one expense** counts once: the participants are deduplicated, so the result is not wrong.
- **Unusual characters in names** (control or bidi characters, `->`, names that look like amounts) are printed as they are. The users are friends typing their own list (U1), not attackers, and the numbers stay correct.
- **Integer-like names** (`"1"`, `"2"`) are listed first in the report, because JavaScript orders integer keys first. Their amounts are unaffected (Human Owner, KP2b round 2).
- **Checked by acceptance, not by unit cases** (Human Owner, KP2b round 2). Unit cases can only compare return values, so two properties are checked elsewhere:
  - `settleDebts` not mutating its input: if it did, the real-run report in `acceptance.json` would show 0 balances.
  - The exact 10,000 / 10,001 expense boundary: a single `raw.length > MAX_EXPENSES` check, confirmed in design.md.
- **Outside U3 (more people or expenses, larger amounts) is refused, not supported.** Raising a bound is a one-line change in `types.ts`.

When the Overall Auditor flags a case on this list, the answer is "accepted by usage", not a new rule. A new case is added here or turned into a rule only if it can make the numbers wrong inside U1–U4 without anyone seeing it.

## 4. Units
1. split_core (lang: typescript | deps: none): Pure expense validation within the usage bounds, exact integer-cent balances, largest-first debt settlement, and the text report (zero I/O)
