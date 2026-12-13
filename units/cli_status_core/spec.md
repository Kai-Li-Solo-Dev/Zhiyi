# cli_status_core Specification

## Goal
Pure, zero-I/O unit stage reconciliation, read-only `場.jsonl` run-log parsing, runnable `Next:` command calculation, and ordered fail-closed gear run planning for `zhiyi/cli/` and `zhiyi/status_io.py`. Keeps every function simple (`C901 <= 6`, `nesting <= 3`, `<= 25 lines`) by decomposing into small helpers (target ~8–12 functions total).

## Requirements

1. **Reconcile unit stages against `.build_manifest.json` (`reconcile_unit_stages`)**:
   - Signature: `reconcile_unit_stages(stages: list[dict], manifest_sha256: str, manifest_mtime: float, log_mtime: float) -> list[dict]`.
   - Always return a new list of shallow-copied stage dicts (never mutate input).
   - Valid manifest: `isinstance(manifest_sha256, str)` and `len(manifest_sha256) == 64` and every char in `"0123456789abcdefABCDEF"`.
   - Active rebuild: `log_mtime > manifest_mtime + 1.0`.
   - If manifest is valid AND rebuild is NOT active: for each stage whose `key` is `"kp2a"` or `"kp3"` and `status != "pass"`, set `status = "pass"`, `summary = "Verified via .build_manifest.json"`, `error = None`.
   - Decompose a small per-stage helper (e.g. `_reconcile_one_stage`) so `reconcile_unit_stages` stays at `C901 <= 4`.

2. **Parse `場.jsonl` run log lines read-only (`parse_run_log_lines`)**:
   - Signature: `parse_run_log_lines(lines: list[str]) -> dict[str, dict]`.
   - Iterate `lines` in order; skip empty/whitespace lines, invalid JSON, or non-dict JSON values.
   - Extract function name from `"函式"` (if non-empty `str`) else `"fn"` (if non-empty `str`); skip if neither is a non-empty `str`.
   - Extract passed bool from `"全過"` if present, else `"passed"` if present, else `False`, coerced with `bool(...)`.
   - Accumulate per function: increment `sent` by 1, overwrite `passed` with the latest row's value, and set `drift = sent >= 4`.
   - Return `{fn_name: {"sent": int, "passed": bool, "drift": bool}}`.
   - Note for KP2a: in `design.md`, explicitly name the example dict keys (e.g. `"foo"`, `"bar"`) used in `cases_parse_run_log_lines.json`, and decompose `_parse_json_dict` + `_extract_row_fields` helpers so every function stays at `C901 <= 5`.

3. **Compute complete runnable `Next:` command (`compute_next_command`)**:
   - Signature: `compute_next_command(unit_rel: str, stages: list[dict]) -> str`.
   - Inspect stages in canonical order `("kp1", "arch", "kp2a", "kp2b", "kp3", "kp4")` using a `{stage["key"]: stage}` lookup.
   - Find the first stage whose `status != "pass"`:
     - `"kp1"` -> `f"zhiyi check-prep {unit_rel}"`
     - `"arch"` -> `f"zhiyi architect {unit_rel}"`
     - `"kp2a"` -> `f"zhiyi check-design {unit_rel}"`
     - `"kp2b"` -> `f"zhiyi audit {unit_rel}"`
     - `"kp3"`: if `stage.get("status") == "fail"`, extract the first identifier (`[A-Za-z_][A-Za-z0-9_]*`) after `":"` in `(stage.get("error") or {}).get("headline", "")`; if found return `f"zhiyi architect {unit_rel} --only {fn}"`, else `f"zhiyi build-unit {unit_rel}"`.
     - `"kp4"` -> `f"zhiyi build {unit_rel}"`
   - If all 6 stages have `status == "pass"`, return `"zhiyi verify ."`.

4. **Plan ordered fail-closed gear run (`plan_gear_run`)**:
   - Signature: `plan_gear_run(unit_rel: str, stages: list[dict], stop_after: str) -> dict`.
   - Canonical gear tuples:
     `[("kp1", "check-prep", "zero-LLM"), ("arch", "architect", "LLM:architect"), ("kp2a", "check-design", "zero-LLM"), ("kp2b", "audit", "LLM:auditor"), ("kp3", "build-unit", "LLM:builder"), ("kp4", "build", "zero-LLM")]`.
   - `stop_after` is a **gear command name** (`"check-prep"`, `"architect"`, `"check-design"`, `"audit"`, `"build-unit"`, `"build"`), or `""` for all 6 gears.
   - Build `steps` up to and including `stop_after` (if `stop_after` matches a gear command name; otherwise all 6 gears).
   - Each step dict: `{"key": key, "command": cmd, "llm": llm, "status": stt, "action": "skip" if stt == "pass" else "run", "pause": (stop_after == cmd)}`.
   - `first_todo`: first `command` in `steps` with `action == "run"`, or `""`.
   - `paused_before`: if `stop_after` matched a gear, the first gear `command` *after* `stop_after` whose status is not `"pass"`, or `""`.
   - `next_cmd`: `f"zhiyi {first_todo} {unit_rel}"` if `first_todo`, else `f"zhiyi {paused_before} {unit_rel}"` if `paused_before`, else `"zhiyi verify ."`.
   - Return `{"steps": steps, "first_todo": first_todo, "paused_before": paused_before, "next_cmd": next_cmd}`.
   - Decompose helpers (`_build_steps`, `_paused_before`, `_select_plan_next`) so every function stays at `C901 <= 5`.

## Scope & Boundaries
- Pure Python 3.11+ standard library only (`json`, `re`); zero disk I/O, zero subprocesses, zero external dependencies.
- Complexity limits: every function MUST stay at `C901 <= 6`, `nesting <= 3`, `<= 25 lines`.
- Every public function accepts and returns only JSON-serializable values.
