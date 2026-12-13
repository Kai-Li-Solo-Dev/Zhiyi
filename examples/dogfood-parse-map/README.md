# dogfood-parse-map — Two-checkpoint Overall Auditor dogfood run

> **English** | [繁體中文](README.zh-TW.md)

Issue #30: `parse_structure_map` (`zhiyi/pipeline/kp_prep.py`) was a 92-line function with cyclomatic complexity 30 mixing Markdown section splitting, bilingual header matching, unit-row regex parsing, and a hand-rolled nested DFS cycle checker.

This folder is the full record of rebuilding it with Zhiyi's **two-layer separation of powers** (PR #84):
- **Macro layer**: long-context Maintainer (Gemini 4 Neon) + stateless, read-only Overall Auditor (Claude via `[models.gate]`) at **two checkpoints only** (`zhiyi gate map` before KP1, `zhiyi gate diff` before PR; `PASS / FLAG / BLOCK` only, never rewrite proposals).
- **Micro layer**: blind Builder + local Gemma 4 12B CPT-LoRA cold auditor (KP2b) + AST complexity cap (KP3, `<= 6` paths).

**Read [`CASE_STUDY.md`](CASE_STUDY.md) first** ([繁體中文](CASE_STUDY.zh-TW.md)) for the full run, including how the stateless diff gate caught a real `UNIT_ROW_RE` behavioral drift after all 235 unit tests and the 12B audit were green.

## What is here

| Path | What |
|---|---|
| `structure_map.md` | Map referencing Python stdlib `configparser` + `graphlib.TopologicalSorter` |
| `acceptance.json` | Real-run acceptance with PR #84 evidence |
| `units/structure_map_parser/` | Full unit artifacts: `spec.md`, `design.md`, `cases_*.json` (169 cases), `prompt_*.txt`, `audit_report.md`, and assembled `structure_map_parser.py` (copied unchanged to `zhiyi/pipeline/structure_map_parser.py`) |

How it is wired into Zhiyi: PR #84 (`zhiyi/pipeline/kp_prep.py`, `zhiyi/pipeline/architect_direct.py`, `tests/test_parse_structure_map.py`). The two-checkpoint gate commands (`zhiyi gate map` + upgraded `zhiyi gate diff`) were formalized in PR #85.
