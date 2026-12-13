## review_diag_core

### check_method
- 拿到：report: dict
- 交出：dict（鍵為 ok: bool、issue: str、patch: dict）
- 要做的事：依序做以下四個互斥檢查，命中即 return（不得用 `or`/`and`/`in` 串連）：(1) 若 `report.get("方式") == "實跑"` 則回傳 `{"ok": True, "issue": "", "patch": {}}`；(2) 若 `report.get("method") == "real_run"` 則回傳 `{"ok": True, "issue": "", "patch": {}}`；(3) 若 `report.get("method") == "實跑"` 則回傳 `{"ok": False, "issue": 'method="實跑" (mixed EN key + ZH value; expected "real_run")', "patch": {"method": "real_run"}}`；(4) 若 `report.get("方式") == "real_run"` 則回傳 `{"ok": False, "issue": '方式="real_run" (mixed ZH key + EN value; expected "實跑")', "patch": {"方式": "實跑"}}`。以上皆未命中時，用 dict-lookup 取代 if 三元：`key = {True: "方式", False: "method"}["方式" in report]`、`expected = {True: "實跑", False: "real_run"}[key == "方式"]`；最後回傳 `{"ok": False, "issue": f"{key}={report.get(key)!r} (expected {expected!r})", "patch": {key: expected}}`。
- 例子：check_method({"方式": "實跑"}) -> {"ok": True, "issue": "", "patch": {}}；check_method({"method": "real_run"}) -> {"ok": True, "issue": "", "patch": {}}；check_method({"method": "實跑"}) -> {"ok": False, "issue": 'method="實跑" (mixed EN key + ZH value; expected "real_run")', "patch": {"method": "real_run"}}；check_method({"方式": "real_run"}) -> {"ok": False, "issue": '方式="real_run" (mixed ZH key + EN value; expected "實跑")', "patch": {"方式": "實跑"}}；check_method({"method": "dry_run"}) -> {"ok": False, "issue": "method='dry_run' (expected 'real_run')", "patch": {"method": "real_run"}}；check_method({}) -> {"ok": False, "issue": "method=None (expected 'real_run')", "patch": {"method": "real_run"}}；check_method({"方式": "whatever"}) -> {"ok": False, "issue": "方式='whatever' (expected '實跑')", "patch": {"方式": "實跑"}}。

### _format_side
- 拿到：items: list[str]（已排序的檔案路徑清單）
- 交出：str
- 要做的事：若 len(items) <= 8 則回傳 ", ".join(items)；否則回傳 ", ".join(items[:8]) + f" (+{len(items) - 8} more)"。
- 例子：_format_side(["a", "b"]) -> "a, b"；_format_side(["a","b","c","d","e","f","g","h","i"]) -> "a, b, c, d, e, f, g, h (+1 more)"。

### _format_detail
- 拿到：missing: list[str], extra: list[str]
- 交出：str
- 要做的事：令 parts = []；若 missing 非空則 parts.append("missing: " + _format_side(missing))；若 extra 非空則 parts.append("extra: " + _format_side(extra))；回傳 " | ".join(parts)。
- 例子：_format_detail(["a"], []) -> "missing: a"；_format_detail([], ["b"]) -> "extra: b"；_format_detail(["a"], ["b"]) -> "missing: a | extra: b"；_format_detail([], []) -> ""。

### check_files
- 拿到：cur_files: any（可能為 None 或非 list）, staged_files: list[str], label: str
- 交出：dict（鍵為 ok: bool、issue: str、missing: list[str]、extra: list[str]、detail: str）
- 要做的事：令 staged = sorted(staged_files)；若 not staged 則回傳 {"ok": False, "issue": "no staged changes to review", "missing": [], "extra": [], "detail": ""}；若 not isinstance(cur_files, list) 則回傳 {"ok": False, "issue": f"{label} is missing or not a list", "missing": staged, "extra": [], "detail": f"missing ({len(staged)} staged file(s))"}；若 cur_files == staged 則回傳 {"ok": True, "issue": "", "missing": [], "extra": [], "detail": ""}；若 sorted(cur_files) == staged 則回傳 {"ok": False, "issue": f"{label} is not sorted alphabetically", "missing": [], "extra": [], "detail": "sort the file list alphabetically"}；令 missing = sorted(set(staged) - set(cur_files))；令 extra = sorted(set(cur_files) - set(staged))；令 detail = _format_detail(missing, extra)；回傳 {"ok": False, "issue": f"{label} does not match staged changes", "missing": missing, "extra": extra, "detail": detail}。
- 例子：check_files(["a","b"], ["a","b"], "changed_files") -> {"ok": True, "issue": "", "missing": [], "extra": [], "detail": ""}；check_files(["b","a"], ["a","b"], "changed_files") -> {"ok": False, "issue": "changed_files is not sorted alphabetically", "missing": [], "extra": [], "detail": "sort the file list alphabetically"}；check_files(["a"], ["a","b"], "changed_files") -> {"ok": False, "issue": "changed_files does not match staged changes", "missing": ["b"], "extra": [], "detail": "missing: b"}；check_files(None, ["a"], "changed_files") -> {"ok": False, "issue": "changed_files is missing or not a list", "missing": ["a"], "extra": [], "detail": "missing (1 staged file(s))"}；check_files([], [], "changed_files") -> {"ok": False, "issue": "no staged changes to review", "missing": [], "extra": [], "detail": ""}。

### _check_unit
- 拿到：sr: dict, expected_unit: str
- 交出：dict（鍵為 ok: bool、issue: str、key: str、value: str）
- 要做的事：令 key = "單元" if "單元" in sr else "unit"；令 val = sr.get(key)；若 val == expected_unit 則回傳 {"ok": True, "issue": "", "key": key, "value": expected_unit}；否則回傳 {"ok": False, "issue": f"{key}={val!r} (expected {expected_unit!r})", "key": key, "value": expected_unit}。
- 例子：_check_unit({"unit": "u1"}, "u1") -> {"ok": True, "issue": "", "key": "unit", "value": "u1"}；_check_unit({"unit": "u2"}, "u1") -> {"ok": False, "issue": "unit='u2' (expected 'u1')", "key": "unit", "value": "u1"}；_check_unit({"單元": "u1"}, "u1") -> {"ok": True, "issue": "", "key": "單元", "value": "u1"}。

### _check_reason
- 拿到：sr: dict
- 交出：dict（鍵為 ok: bool、issue: str、key: str、value: str）
- 要做的事：令 key = "歸屬理由" if "歸屬理由" in sr else "reason"；令 val = sr.get(key)；令 ok = isinstance(val, str) and val.strip() != ""；若 ok 則回傳 {"ok": True, "issue": "", "key": key, "value": ""}；否則回傳 {"ok": False, "issue": f"{key} is missing or empty", "key": key, "value": ""}。
- 例子：_check_reason({"reason": "why"}) -> {"ok": True, "issue": "", "key": "reason", "value": ""}；_check_reason({}) -> {"ok": False, "issue": "reason is missing or empty", "key": "reason", "value": ""}；_check_reason({"reason": "   "}) -> {"ok": False, "issue": "reason is missing or empty", "key": "reason", "value": ""}。

### _resolve_sr
- 拿到：report: dict
- 交出：dict（鍵為 sr_key: str、sr: dict）
- 要做的事：令 sr_key = "結構驗證" if "結構驗證" in report else "structure_review"；令 sr = report.get(sr_key)；若 not isinstance(sr, dict) 則 sr = {}；回傳 {"sr_key": sr_key, "sr": sr}。
- 例子：_resolve_sr({"結構驗證": {"unit": "u1"}}) -> {"sr_key": "結構驗證", "sr": {"unit": "u1"}}；_resolve_sr({}) -> {"sr_key": "structure_review", "sr": {}}；_resolve_sr({"structure_review": None}) -> {"sr_key": "structure_review", "sr": {}}。

### _truncate_display
- 拿到：patch: dict, sr_key: str
- 交出：dict
- 要做的事：令 out = {}；對 patch 的每個 k, v：若 k == sr_key 且 isinstance(v, dict) 則令 inner = dict(v)；令 cf = inner.get("changed_files")；若 isinstance(cf, list) and len(cf) > 10 則 inner["changed_files"] = cf[:10] + ["..."]；令 out[k] = inner；否則令 out[k] = v；回傳 out。
- 例子：_truncate_display({"structure_review": {"changed_files": list(range(11))}}, "structure_review") -> {"structure_review": {"changed_files": [0,1,2,3,4,5,6,7,8,9,"..."]}}；_truncate_display({"method": "real_run"}, "structure_review") -> {"method": "real_run"}。

### _build_message
- 拿到：report_path: str, path_note: str, issues: list[str], detail: str, display_patch: dict
- 交出：str
- 要做的事：令 lines = []；若 path_note 非空則 lines.append(f"Where : {report_path} ({path_note})") 否則 lines.append(f"Where : {report_path}")；lines.append(f"Why   : {'; '.join(issues)}")；若 detail 非空則 lines.append(f"How   : {detail}")；若 display_patch 非空則 lines.append(f"Patch :\n{json.dumps(display_patch, ensure_ascii=False, indent=2)}")；回傳 "\n".join(lines)。
- 例子：_build_message("a.json", "fallback", ["bad"], "", {}) -> "Where : a.json (fallback)\nWhy   : bad"；_build_message("a.json", "", ["bad"], "missing: x", {"k": "v"}) -> "Where : a.json\nWhy   : bad\nHow   : missing: x\nPatch :\n{\n  \"k\": \"v\"\n}"。

### diagnose_review
- 拿到：report_path: str, path_note: str, report: dict, staged_files: list[str], expected_unit: str
- 交出：dict（鍵為 ok: bool、issues: list[str]、missing: list[str]、extra: list[str]、patch: dict、message: str）
- 要做的事：呼叫 `r = _resolve_sr(report)` 取 `sr_key = r["sr_key"]`、`sr = r["sr"]`；呼叫 `method_res = check_method(report)`；呼叫 `unit_res = _check_unit(sr, expected_unit)`；呼叫 `reason_res = _check_reason(sr)`；用 dict-lookup 取代 if 決定 changed_files 鍵名：`cf_key = {True: "變更檔案", False: "changed_files"}["變更檔案" in sr]`；呼叫 `files_res = check_files(sr.get(cf_key), staged_files, cf_key)`；彙整 issues 用 `list(filter(None, [...]))`（不可用 list comprehension）：`issues = list(filter(None, [method_res["issue"], unit_res["issue"], reason_res["issue"], files_res["issue"]]))`；若 `not issues` 則立即回傳 `{"ok": True, "issues": [], "missing": [], "extra": [], "patch": {}, "message": ""}`；令 `nested = {}`、以 `for x in (unit_res, reason_res):` 疊代，迴圈內若 `not x["ok"]` 則 `nested[x["key"]] = x["value"]`；若 `not files_res["ok"]` 則 `nested[cf_key] = sorted(staged_files)`；令 `patch = dict(method_res["patch"])`，若 `nested` 非空則 `patch[sr_key] = nested`；令 `display = _truncate_display(patch, sr_key)`；呼叫 `_build_message(report_path, path_note, issues, files_res["detail"], display)` 取得 message；回傳 `{"ok": False, "issues": issues, "missing": files_res["missing"], "extra": files_res["extra"], "patch": patch, "message": message}`。測試資料一律使用零填充檔名（`a01`、`a02`、…、`a11`）確保 `sorted()` 順序與預期一致。
- 例子：diagnose_review("acceptance.json", "", {"method": "real_run", "structure_review": {"unit": "u1", "reason": "why", "changed_files": ["a"]}}, ["a"], "u1") -> {"ok": True, "issues": [], "missing": [], "extra": [], "patch": {}, "message": ""}；diagnose_review("acceptance.json", "fallback", {"method": "dry_run", "structure_review": {"unit": "u2", "reason": "", "changed_files": ["b"]}}, ["a"], "u1") -> {"ok": False, "issues": ["method='dry_run' (expected 'real_run')", "unit='u2' (expected 'u1')", "reason is missing or empty", "changed_files does not match staged changes"], "missing": ["a"], "extra": ["b"], "patch": {"method": "real_run", "structure_review": {"unit": "u1", "reason": "", "changed_files": ["a"]}}, "message": "Where : acceptance.json (fallback)\nWhy   : method='dry_run' (expected 'real_run'); unit='u2' (expected 'u1'); reason is missing or empty; changed_files does not match staged changes\nHow   : missing: a | extra: b\nPatch :\n{\n  \"method\": \"real_run\",\n  \"structure_review\": {\n    \"unit\": \"u1\",\n    \"reason\": \"\",\n    \"changed_files\": [\n      \"a\"\n    ]\n  }\n}"}；diagnose_review("acceptance.json", "", {"method": "real_run", "structure_review": {"unit": "u1", "reason": "why", "changed_files": []}}, ["a01", "a02", "a03", "a04", "a05", "a06", "a07", "a08", "a09", "a10", "a11"], "u1") -> {"ok": False, "issues": ["changed_files does not match staged changes"], "missing": ["a01", "a02", "a03", "a04", "a05", "a06", "a07", "a08", "a09", "a10", "a11"], "extra": [], "patch": {"structure_review": {"changed_files": ["a01", "a02", "a03", "a04", "a05", "a06", "a07", "a08", "a09", "a10", "a11"]}}, "message": "Where : acceptance.json\nWhy   : changed_files does not match staged changes\nHow   : missing: a01, a02, a03, a04, a05, a06, a07, a08 (+3 more)\nPatch :\n{\n  \"structure_review\": {\n    \"changed_files\": [\n      \"a01\",\n      \"a02\",\n      \"a03\",\n      \"a04\",\n      \"a05\",\n      \"a06\",\n      \"a07\",\n      \"a08\",\n      \"a09\",\n      \"a10\",\n      \"...\"\n    ]\n  }\n}"}。

## Requirement Coverage
- 1: check_method
- 2: check_files, _format_side, _format_detail
- 3: diagnose_review, _resolve_sr, _check_unit, _check_reason, _truncate_display, _build_message
