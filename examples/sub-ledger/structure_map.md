# sub-ledger Structure Map

## 1. Reference Structure
- **Reference Product**: **Wallos** (`ellite/Wallos`, open-source self-hosted personal subscription tracker; studied via public repository docs & schema design).
- **Reference Layering**:
  1. **Storage Layer** (`wallos.db` SQLite): stores `subscriptions` table (`name`, `price`, `cycle`, `frequency`, `next_payment`, `category`, `inactive`).
     - *Benefit*: single-file ACID persistence, easy queries. *Cost*: SQL migrations & PHP/SQLite coupling.
  2. **Cycle & Frequency Validation Layer**: validates `cycle` / `frequency` before date stepping to prevent malformed cycles or infinite rollover loops.
     - *Benefit*: prevents DoS/infinite loops on bad billing rules. *Cost*: scattered across PHP handlers.
  3. **Payment Rollover & Projection Layer**: computes `next_payment` from billing anchor + cycle, projects upcoming renewals and monthly/yearly totals.
     - *Benefit*: accurate monthly normalization across weekly/monthly/yearly bills. *Cost*: coupled to DB rows and multi-currency tables.
  4. **Presentation & Notification Layer** (PHP views + cron alerts via Email/Discord/Telegram): renders dashboards and fires renewal reminders.
     - *Benefit*: rich self-hosted UX. *Cost*: requires PHP runtime + cron daemon.

## 2. Current Structure
- Fresh project initialized via `zhiyi init-product` (`units/ledger_core/` scaffolded; zero implementation code yet).

## 3. Target Structure
- **Side-by-Side Alignment (what we keep vs. omit from Wallos)**:
  - **Keep**: strict billing-cycle validation (fail-closed, zero infinite loops), deterministic `next_due` rollover, exact integer-cent monthly normalization, upcoming renewal projection, and category breakdown.
  - **Omit**: PHP runtime, SQLite migrations, multi-currency FX APIs, and cron notification daemons — users who fork `sub-ledger` want a tiny, readable Python tool they can customize in minutes.
- **Layering**:
  1. `core/ledger_core.py` (`strict` layer, compiled from `units/ledger_core/` via Zhiyi KP1-KP4): zero-I/O pure functions using integer cents (`int`) and ISO dates (`YYYY-MM-DD`).
  2. `app.py` + `static/index.html` (`shell` layer): zero-dependency `http.server` + JSON persistence (`~/.sub-ledger.json`).
- **Concrete Dry-Run Trace (to entry-function granularity)**:
  - Input: `{"id": "vps", "name": "VPS Box", "amount_cents": 1200, "cycle": "yearly", "next_due": "2026-01-31", "category": "infra", "active": True}` with `as_of = "2026-02-15"`, `within_days = 30`.
  - `validate_subscription(sub)` -> strips `id`/`name`/`category`, validates `amount_cents > 0` (int, not bool), `cycle in ("weekly","monthly","yearly")`, valid ISO `next_due`, bool `active` (~15 lines, <=5 branches).
  - `monthly_cost_cents(sub)` -> lookup/formula by `cycle` (`weekly`: `round(amt * 52 / 12)`, `monthly`: `amt`, `yearly`: `round(amt / 12)`); returns `0` if `not active` -> `100` cents (~6 lines, <=3 branches).
  - `advance_next_due("2026-01-31", "monthly", "2026-02-15")` -> steps month by +1 clamping to `calendar.monthrange(y, m)[1]` -> `"2026-02-28"` (~16 lines, <=5 branches).
  - `upcoming_renewals(subs, "2026-02-15", 30)` -> filters active subs with `0 <= (due - as_of).days <= 30`, sorts by `(next_due, id)`, returns dicts with `days_until` (~14 lines, <=4 branches).
  - `summarize_ledger(subs)` -> aggregates `active_count`, `monthly_total_cents`, `yearly_total_cents`, `by_category` using `monthly_cost_cents` (~14 lines, <=3 branches).

## 4. Units
1. ledger_core (lang: python | deps: none): Pure subscription validation, monthly cost normalization, next-due rollover, upcoming renewal filtering, and category summary (zero external I/O)
