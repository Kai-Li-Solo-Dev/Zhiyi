# sub-ledger

A personal subscription & recurring expense tracker modeled after **[Wallos](https://github.com/ellite/Wallos)** — built end-to-end with **[Zhiyi](https://github.com/Kai-Li-Solo-Dev/Zhiyi)** in **All-Cloud Standard Mode (0 GPU, DeepSeek via OpenRouter)** following the full `structure-map` + `architect` skill workflow.

## Architecture

- **`structure_map.md`**: side-by-side comparison against Wallos's 4-layer architecture + entry-function dry-run trace.
- **`core/ledger_core.py`** (`strict` layer, 5 functions, zero hand-edited lines): compiled via Zhiyi KP1 -> KP4 (`validate_subscription`, `monthly_cost_cents`, `advance_next_due`, `upcoming_renewals`, `summarize_ledger`).
- **`app.py` + `static/index.html`** (`shell` layer): zero-dependency local web UI + JSON persistence (`~/.sub-ledger.json`).

## Quick Start

```bash
python3 app.py
# Open http://127.0.0.1:8787
```

Run tests:

```bash
pytest -q
```
