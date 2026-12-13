# review_diag_core Specification

## Goal
Small, pure, zero-I/O acceptance-report validator and actionable diagnostic formatter for `zhiyi/guard/guard.py::review()`. Replaces the single generic error with exact file path, per-field failures, missing/extra staged files, and a minimal JSON patch.

## Requirements

1. **Validate `method` / `方式` (`check_method`)**:
   - Signature: `check_method(report: dict) -> dict`.
   - Valid when `report.get("方式") == "實跑"` or `report.get("method") == "real_run"`: return `{"ok": True, "issue": "", "patch": {}}`.
   - Mixed EN/ZH detection:
     - `report.get("method") == "實跑"` -> `{"ok": False, "issue": 'method="實跑" (mixed EN key + ZH value; expected "real_run")', "patch": {"method": "real_run"}}`.
     - `report.get("方式") == "real_run"` -> `{"ok": False, "issue": '方式="real_run" (mixed ZH key + EN value; expected "實跑")', "patch": {"方式": "實跑"}}`.
   - Otherwise pick `key = "方式"` if `"方式" in report` else `"method"`, `expected = "實跑"` if `key == "方式"` else `"real_run"`, and return `{"ok": False, "issue": f"{key}={report.get(key)!r} (expected {expected!r})", "patch": {key: expected}}`.

2. **Validate `changed_files` / `變更檔案` (`check_files`)**:
   - Signature: `check_files(cur_files, staged_files: list[str], label: str) -> dict`.
   - `staged = sorted(staged_files)`.
   - If `not staged`: return `{"ok": False, "issue": "no staged changes to review", "missing": [], "extra": [], "detail": ""}`.
   - If `not isinstance(cur_files, list)`: return `{"ok": False, "issue": f"{label} is missing or not a list", "missing": staged, "extra": [], "detail": f"missing ({len(staged)} staged file(s))"}`.
   - If `cur_files == staged`: return `{"ok": True, "issue": "", "missing": [], "extra": [], "detail": ""}`.
   - If `sorted(cur_files) == staged`: return `{"ok": False, "issue": f"{label} is not sorted alphabetically", "missing": [], "extra": [], "detail": "sort the file list alphabetically"}`.
   - Otherwise compute `missing = sorted(set(staged) - set(cur_files))` and `extra = sorted(set(cur_files) - set(staged))`. Format `detail` with up to 8 items per non-empty side (appending ` (+N more)` when > 8), joined by `" | "`. Return `{"ok": False, "issue": f"{label} does not match staged changes", "missing": missing, "extra": extra, "detail": detail}`.

3. **Diagnose acceptance report and format message (`diagnose_review`)**:
   - Signature: `diagnose_review(report_path: str, path_note: str, report: dict, staged_files: list[str], expected_unit: str) -> dict`.
   - Resolve nested review dict: `sr_key = "結構驗證"` if `"結構驗證" in report` else `"structure_review"`; `sr = report.get(sr_key)` if `isinstance(report.get(sr_key), dict)` else `{}`.
   - Check 4 items:
     - `method` via `check_method(report)`.
     - `unit` (`單元` if in `sr` else `unit`): must equal `expected_unit`.
     - `reason` (`歸屬理由` if in `sr` else `reason`): must be a non-empty stripped string.
     - `changed_files` (`變更檔案` if in `sr` else `changed_files`) via `check_files`.
   - Build minimal `patch` dict with ONLY failing keys (nested under `sr_key` for `unit`/`reason`/`changed_files`). For display in `message`, if `changed_files` patch has `> 10` items, truncate the display copy to first 10 items + `["..."]` (keep full list in returned `patch`).
   - Build concise multi-line `message` when not OK:
     - `f"Where : {report_path} ({path_note})"` (or `f"Where : {report_path}"` if `path_note` empty)
     - `f"Why   : {'; '.join(issues)}"`
     - `f"How   : {detail}"` (only if `detail` non-empty)
     - `f"Patch :\n{json.dumps(display_patch, ensure_ascii=False, indent=2)}"` (only if `display_patch` non-empty)
   - When OK, `message = ""`.
   - Return `{"ok": bool, "issues": list[str], "missing": list[str], "extra": list[str], "patch": dict, "message": str}`.

## Scope & Boundaries
- Pure Python 3.11+ standard library only (`json`); zero disk I/O, zero subprocesses.
- Keep unit ultra-lean (6–10 small functions total); EVERY function strictly at `C901 <= 6`, `nesting <= 3`, `<= 25 lines` (avoid boolean `or`/`and` chains and stacked list comprehensions).
