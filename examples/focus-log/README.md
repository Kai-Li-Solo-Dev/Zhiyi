# focus-log

A local developer focus timer & daily Markdown worklog modeled after **[Timewarrior](https://github.com/GothenburgBitFactory/timewarrior)** — built end-to-end with **[Zhiyi](https://github.com/Kai-Li-Solo-Dev/Zhiyi)** in **Hybrid Local Mode** following the full `structure-map` + `architect` skill workflow:

- **Architect**: DeepSeek (`deepseek/deepseek-chat` via OpenRouter) — **\$0.0041**
- **Cold Auditor (KP2b)**: Local **Gemma 4 12B CPT-LoRA** on RTX 3060 — caught 3 real boundary issues (`audit_report_round1_flag.md`, \$0.00)
- **Code Builder (KP3)**: Local **Gemma 4 E4B CPT-LoRA** on RTX 2060 — **5/5 functions passed (\$0.00)**

## Architecture

- **`structure_map.md`**: side-by-side comparison against Timewarrior's flat-file + single-open-interval architecture + entry-function dry-run trace.
- **`core/timeline_core.py`** (`strict` layer, 5 functions, zero hand-edited lines): compiled via Zhiyi KP1 -> KP4 (`start_interval`, `stop_interval`, `interval_minutes`, `summarize_by_tag`, `format_daily_log`).
- **`app.py` + `static/index.html`** (`shell` layer): zero-dependency local web UI + JSON persistence (`~/.focus-log.json`).

## Quick Start

```bash
python3 app.py
# Open http://127.0.0.1:8788
```

Run tests:

```bash
pytest -q
```
