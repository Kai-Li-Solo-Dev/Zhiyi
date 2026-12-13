# focus-log Structure Map

## 1. Reference Structure
- **Reference Product**: **Timewarrior** (`GothenburgBitFactory/timewarrior`, mature open-source local-first CLI time tracker; studied via public docs & data format specs).
- **Reference Layering**:
  1. **Flat-File Storage Layer** (`YYYY-MM.data` + `tags.data` + `undo.data`): plain-text chronological interval logs per month.
     - *Benefit*: human-readable, local-first, zero SQL dependency. *Cost*: custom parser and undo-log maintenance.
  2. **Interval Timeline Processor**: enforces a single continuous non-overlapping timeline with **at most one open interval** (`end is None`, always the latest entry); supports closed intervals (`start` + `end`), tags, and `@1`/`@2` reverse indexing.
     - *Benefit*: impossible to double-count overlapping focus blocks; simple mental model. *Cost*: synthetic exclusion splitting (weekends/holidays) adds engine complexity.
  3. **Reporting & Export Layer**: summarizes tracked duration by tag/date and exports JSON/tables via external extensions.
     - *Benefit*: composable reporting. *Cost*: requires external report scripts.

## 2. Current Structure
- Fresh project initialized via `zhiyi init-product` (`units/timeline_core/` scaffolded; Hybrid Local mode: DeepSeek Architect + local Gemma 4 12B/4B CPT-LoRA).

## 3. Target Structure
- **Side-by-Side Alignment (what we keep vs. omit from Timewarrior)**:
  - **Keep**: Timewarrior's core invariant (**at most one open interval**, non-overlapping timeline), normalized tags, exact minute-duration computation, per-tag & per-day summaries, and Markdown worklog export.
  - **Omit**: synthetic exclusion calendars, `undo.data` binary journaling, and custom `.data` text parser — use standard JSON persistence in a thin local web shell so any developer can fork and customize in minutes.
- **Layering**:
  1. `core/timeline_core.py` (`strict` layer, compiled from `units/timeline_core/` via Zhiyi KP1-KP4): zero-I/O pure timeline & summary functions using ISO timestamps (`YYYY-MM-DDTHH:MM`).
  2. `app.py` + `static/index.html` (`shell` layer): zero-dependency local web timer/worklog + JSON persistence (`~/.focus-log.json`).
- **Concrete Dry-Run Trace (to entry-function granularity)**:
  - Input: `intervals = []`, start `"2026-12-10T09:00"` with tags `["DeepWork", " zhiyi "]`, stop `"2026-12-10T10:30"`.
  - `start_interval(intervals, "2026-12-10T09:00", ["DeepWork", " zhiyi "], "Design gates")` -> validates ISO timestamp `YYYY-MM-DDTHH:MM`, rejects if any interval is already open (`end is None`) or `start` precedes last closed `end`, normalizes tags to `["deepwork", "zhiyi"]`, returns new list with `{"start": "2026-12-10T09:00", "end": None, "tags": ["deepwork", "zhiyi"], "note": "Design gates"}` (~16 lines, <=5 branches).
  - `stop_interval(intervals, "2026-12-10T10:30")` -> validates timestamp, finds the single open interval (else raises `ValueError`), ensures `end > start`, returns new list with `end` filled (~14 lines, <=4 branches).
  - `interval_minutes(interval)` -> computes `(end - start)` in whole minutes for a closed interval (raises `ValueError` if open or `end <= start`) -> `90` (~10 lines, <=3 branches).
  - `summarize_by_tag(intervals)` -> sums closed `interval_minutes` per tag (untagged goes to `"untagged"`), returns sorted dict `{"deepwork": 90, "zhiyi": 90}` (~14 lines, <=4 branches).
  - `format_daily_log(intervals, day)` -> filters closed intervals whose `start[:10] == day`, formats `- HH:MM-HH:MM (90m) #deepwork #zhiyi — Design gates` joined by `\n` (~14 lines, <=4 branches).

## 4. Units
1. timeline_core (lang: python | deps: none): Pure non-overlapping interval timeline, duration math, tag aggregation, and daily Markdown log formatting (zero external I/O)
