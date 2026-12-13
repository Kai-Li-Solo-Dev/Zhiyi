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

export function normalizeName(value: unknown, field: string): string {
  if (typeof value !== 'string') {
    throw new Error(`${field} must be a string`);
  }
  const trimmed = value.trim();
  if (trimmed === '') {
    throw new Error(`${field} must not be empty`);
  }
  return trimmed;
}

export function normalizeRecord(item: unknown, index: number): Expense {
  const prefix = `expense ${index}`;
  if (typeof item !== 'object' || item === null || Array.isArray(item)) {
    throw new Error(`${prefix}: must be an object`);
  }
  const rec = item as Record<string, unknown>;
  const payer = normalizeName(rec.payer, `${prefix}: payer`);
  const amount = rec.amountCents;
  if (typeof amount !== 'number' || !Number.isInteger(amount) || amount < 1 || amount > MAX_AMOUNT_CENTS) {
    throw new Error(`${prefix}: amountCents must be an integer in 1..${MAX_AMOUNT_CENTS}`);
  }
  if (!Array.isArray(rec.participants) || rec.participants.length === 0) {
    throw new Error(`${prefix}: participants must be a non-empty array`);
  }
  const names = rec.participants.map((p: unknown) => normalizeName(p, `${prefix}: participant`));
  const participants = [...new Set(names)].sort();
  return { payer, amountCents: amount, participants };
}

export function normalizeExpenses(raw: unknown): Expense[] {
  if (!Array.isArray(raw)) {
    throw new Error("expenses must be an array");
  }
  if (raw.length === 0 || raw.length > MAX_EXPENSES) {
    throw new Error(`expenses must contain 1..${MAX_EXPENSES} items`);
  }
  const result: Expense[] = raw.map((item: unknown, i: number) => normalizeRecord(item, i));
  const people = new Set<string>();
  for (const expense of result) {
    people.add(expense.payer);
    for (const participant of expense.participants) {
      people.add(participant);
    }
  }
  if (people.size > MAX_PEOPLE) {
    throw new Error(`too many people: ${people.size} > ${MAX_PEOPLE}`);
  }
  return result;
}

export function computeBalances(expenses: Expense[]): Record<string, number> {
  const set = new Set<string>();
  for (const e of expenses) {
    set.add(e.payer);
    for (const p of e.participants) {
      set.add(p);
    }
  }
  const names = [...set].sort();
  const result: Record<string, number> = Object.fromEntries(names.map((n) => [n, 0]));
  for (const e of expenses) {
    result[e.payer] += e.amountCents;
    const n = e.participants.length;
    const base = Math.floor(e.amountCents / n);
    const rem = e.amountCents % n;
    e.participants.forEach((p, i) => {
      result[p] -= base + (i < rem ? 1 : 0);
    });
  }
  return result;
}

export function validateBalances(balances: Record<string, number>): void {
  const keys = Object.keys(balances);
  if (keys.length > MAX_PEOPLE) {
    throw new Error(`too many people: ${keys.length} > ${MAX_PEOPLE}`);
  }
  let sum = 0;
  for (const k of keys) {
    const v = balances[k];
    if (!Number.isInteger(v)) {
      throw new Error(`balance of ${k} must be an integer`);
    }
    if (Math.abs(v) > MAX_BALANCE_CENTS) {
      throw new Error(`balance of ${k} is out of range`);
    }
    sum += v;
  }
  if (sum !== 0) {
    throw new Error(`balances must sum to 0, got ${sum}`);
  }
}

export function pickLargest(entries: BalanceEntry[], sign: number): BalanceEntry | null {
  let best: BalanceEntry | null = null;
  for (const e of entries) {
    const s = e.cents * sign;
    if (s > 0 && (best === null || s > best.cents * sign)) {
      best = e;
    }
  }
  return best;
}

export function settleDebts(balances: Record<string, number>): Transfer[] {
  validateBalances(balances);
  const work: BalanceEntry[] = Object.keys(balances).sort().map(name => ({ name, cents: balances[name] }));
  const transfers: Transfer[] = [];
  while (true) {
    const d = pickLargest(work, -1);
    if (d === null) break;
    const c = pickLargest(work, 1);
    if (c === null) break;
    const amount = Math.min(-d.cents, c.cents);
    transfers.push({ from: d.name, to: c.name, amountCents: amount });
    d.cents += amount;
    c.cents -= amount;
  }
  return transfers;
}

export function formatCents(cents: number, signed: boolean): string {
  const abs = Math.abs(cents);
  const whole = Math.floor(abs / 100);
  const frac = String(abs % 100).padStart(2, '0');
  const body = `${whole}.${frac}`;
  if (!signed || cents === 0) {
    return body;
  }
  return (cents > 0 ? '+' : '-') + body;
}

export function formatReport(balances: Record<string, number>, transfers: Transfer[]): string {
  const lines: string[] = ['Balances:'];
  for (const name of Object.keys(balances)) {
    lines.push(`${name} ${formatCents(balances[name], true)}`);
  }
  lines.push(`Transfers (${transfers.length}):`);
  for (const t of transfers) {
    lines.push(`${t.from} -> ${t.to} ${formatCents(t.amountCents, false)}`);
  }
  return lines.join('\n') + '\n';
}
