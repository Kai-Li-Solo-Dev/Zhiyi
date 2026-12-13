// Shared types and usage bounds for split_core.
// No imports: the Zhiyi build places this file ahead of the functions in the same file.
// No functions here: only types and constants.

type Expense = {
  payer: string;
  amountCents: number;
  participants: string[];
};

type Transfer = {
  from: string;
  to: string;
  amountCents: number;
};

// Internal working entry used by settleDebts / pickLargest (mutable copy, never the input object).
type BalanceEntry = {
  name: string;
  cents: number;
};

// Single owner of the U3 usage bounds. Every check uses these constants, never literals.
const MAX_EXPENSES = 10000;
const MAX_AMOUNT_CENTS = 100000000;
const MAX_PEOPLE = 100;
const MAX_BALANCE_CENTS = MAX_EXPENSES * MAX_AMOUNT_CENTS;
