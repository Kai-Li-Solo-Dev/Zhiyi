# Group B Prompt (verbatim)

Given to one fresh Claude agent. It worked in an empty folder and was told not to read any Zhiyi files or search for Zhiyi. The scope matches `examples/sub-ledger`; no design decisions from `spec.md` (integer cents, month-end clamping rules, strictness rules) were included.

---

Build me a personal subscription & recurring expense tracker, kind of like Wallos. Python only, standard library only (no pip packages for the app itself; pytest is fine for tests). I want a small local web UI on 127.0.0.1 that saves data to a local JSON file.

Each subscription has: an id, a name, an amount, a billing cycle (weekly, monthly or yearly), the next due date, a category (default 'general' if not given), and whether it's active (default active).

It should:
- validate subscriptions properly and reject bad input,
- show what each subscription costs per month, normalized across cycles,
- roll a subscription's next due date forward to today (or a given date) based on its cycle,
- list upcoming renewals within the next N days,
- show a summary: number of active subscriptions, monthly total, yearly total, and monthly totals by category.

Please include tests. I care about this being easy to maintain and extend later.
