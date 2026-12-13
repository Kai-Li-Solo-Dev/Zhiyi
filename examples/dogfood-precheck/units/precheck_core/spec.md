# precheck_core Specification

## Goal
- Language-free rules of Zhiyi's KP2a empty-shell precheck: are a unit's case files usable exam material?
- The shell reads the case files, builds a stub for every function whose body stops at once with the marker
  `ZHIYI_STUB`, runs the normal exam runner on it, and passes the results here. This unit decides which problems
  exist; it never reads files, runs programs, or knows any programming language.
- Output is a list of problem records; the shell turns them into text. A problem record is a dict
  `{"file": str, "case": int | None, "name": str | None, "reason": str, "detail": str}` where `file` is
  `cases_<fn>.json`, `case` is the 1-based case number (None for whole-file problems), `name` is the case's `名字`
  when it has one (else None), `reason` is one of the fixed codes below, and `detail` is a short fact (may be "").
- Done when both entry functions pass their cases and a unit with no problems returns `[]`.

## Requirements
1. **`case_file_problems(fn_names: list[str], case_files: dict) -> list[dict]`** — required entry point.
   `case_files[name]` is one of `{"status": "missing"}`, `{"status": "bad_json", "error": str}`,
   `{"status": "ok", "data": <any parsed JSON>}`. Check every name in `fn_names` in order and collect problems:
   - status `missing` -> reason `missing_file`; status `bad_json` -> reason `bad_json`, detail = the error text;
     in both cases go to the next name.
   - `data` is not a dict -> reason `not_object`, next name.
   - `data.get("函式") != name` -> reason `wrong_function_name`, detail = `repr(data.get("函式"))`; keep checking this file.
   - `data.get("題")` is not a list -> reason `cases_not_list`, next name. A list with fewer than 2 items -> reason
     `too_few_cases`, detail = the count as a string; still check its items.
   - each item (case number from 1): not a dict -> reason `case_not_object`; else if any of the keys `名字`, `參數`,
     `預期` is missing -> reason `case_missing_keys`, detail = the missing keys joined by ", " in that order;
     else if `item["參數"]` is not a list -> reason `args_not_list`. At most one problem per item.
2. **`runner_problems(file: str, result: dict, marker: str) -> list[dict]`** — required entry point.
   `result` is what the exam runner returned for one function run on its stub:
   `{"題": [{"名字": str, "給了": str, ...}, ...], "載入": str}` where `載入` exists only when the program could not
   be loaded or compiled.
   - `載入` present -> exactly one problem, reason `load_failed`, `case` None, detail = the `載入` text.
   - otherwise every row (case number from 1) whose `給了` does not contain `marker` -> reason `did_not_reach_stub`,
     `name` = the row's `名字`, detail = the row's `給了`. A row whose `給了` contains `marker` is fine.

## Scope & Boundaries
- Every function must stay within the Python limits checked at build: cyclomatic complexity (paths) <= 6, nesting <= 3, <= 25 non-empty lines. Each `and` / `or` and each comprehension `if` counts as a path; prefer a more basic data representation (sets, dicts, lists of fixed parts) over chains of conditions.
- Pure functions, standard library only; no file reads, no subprocesses, no environment lookups.
- No language names anywhere in this unit. Exception-format and dict-key coverage checks stay in the existing
  `case_contract_check` module (called by the shell for every language) and are not part of this unit.
- Never raise for bad input shapes described above; report them as problems.
