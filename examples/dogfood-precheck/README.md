# dogfood-precheck — Zhiyi rebuilding its own most complex function

> **English** | [繁體中文](README.zh-TW.md)

Issue #30: `precheck_all` (KP2a empty-shell precheck) had cyclomatic complexity 59, five languages in one body, and
its own copy of "turn a case into a program" that had drifted from the real exam. This folder is the full record of
rebuilding it with Zhiyi's own pipeline, with a human (Kai) stopping the Maintainer (Claude Code) whenever it drifted.

**Read [`CASE_STUDY.md`](CASE_STUDY.md) first** ([繁體中文](CASE_STUDY.zh-TW.md)) (issue #16): every stop, the signal behind it, Kai's words, and what
changed — including the eight harness problems the run found and the Maintainer's own mistakes.

## What is here

| Path | What |
|---|---|
| `structure_map.md` | the map argued with Kai: need → reference concept (Exercism, pre-commit, lizard) → current structure → target, seam dry-runs, and "as built" notes |
| `acceptance.json` | real-run acceptance with evidence |
| `research/` | notes on where language knowledge lived in the harness; the script that ran real `tsc` on the real TypeScript examples |
| `units/<unit>/spec.md` | the Maintainer's spec (written from the need, checked against real cases) |
| `units/<unit>/design.md`, `cases_*.json`, `prompt_*.txt` | the Architect's output (Claude) |
| `units/<unit>/audit_report.md` | the cold audit (local Gemma 4 12B) — the last one for each unit |
| `units/<unit>/場.jsonl`, `usage.jsonl` | every Builder run and every model call |
| `units/<unit>/<unit>.py` | the generated code, copied unchanged into `zhiyi/pipeline/` |

The five units: `precheck_core` (language-free rules), `go_case_program`, `c_case_program` (exam programs),
`ts_typecheck_program` (literal calls for `tsc`), `python_param_types` (non-JSON parameter types via `ast`).
How they are wired into the harness: PR #58 (`zhiyi/pipeline/kp_precheck.py`, `exam.py`).

Local paths in the audit reports were shortened to `~/`; the per-unit `報告.txt` files are not included
(regenerate with `zhiyi py units/<unit>`).
