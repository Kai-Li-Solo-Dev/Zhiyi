# precheck_core Design

Language-free rules for the KP2a empty-shell precheck. Pure functions, standard library only. No file reads, no subprocesses, no language names. No function raises on the bad input shapes listed in spec.md; each one is reported as a problem record.

## Problem record (exact shape, used everywhere)

`{"file": str, "case": int | None, "name": str | None, "reason": str, "detail": str}`

- `file`: `"cases_<fn>.json"` for `case_file_problems`. For `runner_problems` it is the `file` argument, used unchanged.
- `case`: 1-based case number, or `None` for problems about the whole file or the whole load.
- `name`: the case's `名字` value when the case is a dict that has the key `"名字"`; otherwise `None`.
- `reason`: one of these exact codes: `missing_file`, `bad_json`, `not_object`, `wrong_function_name`, `cases_not_list`, `too_few_cases`, `case_not_object`, `case_missing_keys`, `args_not_list`, `load_failed`, `did_not_reach_stub`.
- `detail`: a short fact string. It is `""` unless a function below says otherwise.

Key order in every record is always `file, case, name, reason, detail`. Every record is built by calling `make_problem`.

Dry run: `fn_names=["add"]`, `case_files={"add": {"status": "ok", "data": {"函式": "add", "題": [{"名字": "a", "參數": [1], "預期": 2}]}}}` goes through these steps:
1. `case_file_problems` calls `file_problems("add", entry)`.
2. `file_problems` sees status `ok` and calls `data_problems("add", data)`.
3. `data_problems` finds the name matches and `題` is a list, so it calls `list_problems("cases_add.json", [...])`.
4. `list_problems` sees a length of 1 and adds `make_problem("cases_add.json", None, None, "too_few_cases", "1")`.
5. `list_problems` calls `case_problem("cases_add.json", 1, item)`, which returns `None`.
6. The final result is `[{"file": "cases_add.json", "case": None, "name": None, "reason": "too_few_cases", "detail": "1"}]`.

The file name `"cases_" + name + ".json"` is built in only one place: `file_problems`.

## Functions

### make_problem
- 拿到：file: str, case: int | None, name: str | None, reason: str, detail: str
- 交出：dict
- 要做的事：No validation; return the dict literal `{"file": file, "case": case, "name": name, "reason": reason, "detail": detail}` with keys in exactly that order; no branches.
- 例子：make_problem("cases_add.json", None, None, "missing_file", "") -> {"file": "cases_add.json", "case": None, "name": None, "reason": "missing_file", "detail": ""}; make_problem("cases_add.json", 2, "neg", "args_not_list", "") -> {"file": "cases_add.json", "case": 2, "name": "neg", "reason": "args_not_list", "detail": ""}

### missing_keys
- 拿到：item: dict
- 交出：list[str]
- 要做的事：Use the fixed tuple REQUIRED = ("名字", "參數", "預期"); return the list comprehension `[k for k in REQUIRED if k not in item]`, which keeps that fixed order; this is one comprehension, not an if-chain per key; return [] when nothing is missing.
- 例子：missing_keys({"名字": "a", "參數": [], "預期": 1}) -> []; missing_keys({"名字": "a"}) -> ["參數", "預期"]; missing_keys({}) -> ["名字", "參數", "預期"]; missing_keys({"參數": None, "預期": None}) -> ["名字"]

### case_problem
- 拿到：file: str, number: int, item: Any
- 交出：dict | None
- 要做的事：if item is not a dict, return make_problem(file, number, None, "case_not_object", ""); set name = item.get("名字") (None when the key is absent); set missing = missing_keys(item); if missing is non-empty, return make_problem(file, number, name, "case_missing_keys", ", ".join(missing)); if item["參數"] is not a list, return make_problem(file, number, name, "args_not_list", ""); otherwise return None; at most one problem per item, using the early-return order shown (three plain ifs, no elif chain needed).
- 例子：case_problem("cases_add.json", 1, 5) -> {"file": "cases_add.json", "case": 1, "name": None, "reason": "case_not_object", "detail": ""}; case_problem("cases_add.json", 2, {"名字": "b"}) -> {"file": "cases_add.json", "case": 2, "name": "b", "reason": "case_missing_keys", "detail": "參數, 預期"}; case_problem("cases_add.json", 3, {"預期": 1}) -> {"file": "cases_add.json", "case": 3, "name": None, "reason": "case_missing_keys", "detail": "名字, 參數"}; case_problem("cases_add.json", 4, {"名字": "d", "參數": "x", "預期": 1}) -> {"file": "cases_add.json", "case": 4, "name": "d", "reason": "args_not_list", "detail": ""}; case_problem("cases_add.json", 5, {"名字": "e", "參數": [1], "預期": None}) -> None

### list_problems
- 拿到：file: str, cases: list
- 交出：list[dict]
- 要做的事：start problems = []; if len(cases) < 2, append make_problem(file, None, None, "too_few_cases", str(len(cases))) and keep going (do not return); then loop `for number, item in enumerate(cases, start=1)`, call case_problem(file, number, item), and append the result when it is not None; return problems with too_few_cases first and then the item problems in case order.
- 例子：list_problems("cases_add.json", []) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "too_few_cases", "detail": "0"}]; list_problems("cases_add.json", [7]) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "too_few_cases", "detail": "1"}, {"file": "cases_add.json", "case": 1, "name": None, "reason": "case_not_object", "detail": ""}]; list_problems("cases_add.json", [{"名字": "a", "參數": [], "預期": 1}, {"名字": "b", "參數": [], "預期": 2}]) -> []

### data_problems
- 拿到：name: str, file: str, data: Any
- 交出：list[dict]
- 要做的事：if data is not a dict, return [make_problem(file, None, None, "not_object", "")]; start problems = []; if data.get("函式") != name, append make_problem(file, None, None, "wrong_function_name", repr(data.get("函式"))) and keep checking this file; set cases = data.get("題"); if cases is not a list, append make_problem(file, None, None, "cases_not_list", "") and return problems; otherwise return problems + list_problems(file, cases), calling list_problems rather than re-checking items here.
- 例子：data_problems("add", "cases_add.json", [1, 2]) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "not_object", "detail": ""}]; data_problems("add", "cases_add.json", {"函式": "sub", "題": "x"}) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "wrong_function_name", "detail": "'sub'"}, {"file": "cases_add.json", "case": None, "name": None, "reason": "cases_not_list", "detail": ""}]; data_problems("add", "cases_add.json", {"題": [{"名字": "a", "參數": [], "預期": 1}, {"名字": "b", "參數": [], "預期": 2}]}) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "wrong_function_name", "detail": "None"}]; data_problems("add", "cases_add.json", {"函式": "add", "題": [{"名字": "a", "參數": [], "預期": 1}, {"名字": "b", "參數": [], "預期": 2}]}) -> []

### file_problems
- 拿到：name: str, entry: dict | None
- 交出：list[dict]
- 要做的事：set file = "cases_" + name + ".json"; treat entry None as {} (entry = entry or {}); set status = entry.get("status"); if status == "bad_json", return [make_problem(file, None, None, "bad_json", str(entry.get("error", "")))]; if status == "ok", return data_problems(name, file, entry.get("data")); otherwise (status "missing", an absent status, or any other value) return [make_problem(file, None, None, "missing_file", "")]; use two plain ifs plus a final return, not a lookup table.
- 例子：file_problems("add", {"status": "missing"}) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "missing_file", "detail": ""}]; file_problems("add", None) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "missing_file", "detail": ""}]; file_problems("add", {"status": "bad_json", "error": "Expecting value: line 1 column 1 (char 0)"}) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "bad_json", "detail": "Expecting value: line 1 column 1 (char 0)"}]; file_problems("add", {"status": "ok", "data": "hi"}) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "not_object", "detail": ""}]

### case_file_problems
- 拿到：fn_names: list[str], case_files: dict
- 交出：list[dict]
- 要做的事：start problems = []; loop `for name in fn_names` in the given order; for each name call file_problems(name, case_files.get(name)), where a missing key gives None and is reported by file_problems as missing_file, and extend problems with the result; return problems, which is [] when nothing is wrong; do no checks here beyond the loop.
- 例子：case_file_problems([], {}) -> []; case_file_problems(["add", "sub"], {"add": {"status": "missing"}}) -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "missing_file", "detail": ""}, {"file": "cases_sub.json", "case": None, "name": None, "reason": "missing_file", "detail": ""}]; case_file_problems(["add"], {"add": {"status": "ok", "data": {"函式": "add", "題": [{"名字": "a", "參數": [1], "預期": 2}, {"名字": "b", "參數": [2], "預期": 3}]}}}) -> []

### runner_problems
- 拿到：file: str, result: dict, marker: str
- 交出：list[dict]
- 要做的事：if "載入" in result, return [make_problem(file, None, None, "load_failed", str(result["載入"]))] (exactly one problem, no row checks); otherwise loop `for number, row in enumerate(result.get("題", []), start=1)`, set given = str(row.get("給了", "")), and if marker not in given append make_problem(file, number, row.get("名字"), "did_not_reach_stub", given); a row whose 給了 contains marker adds nothing; return the problems list in row order, which is [] when every row reached the stub.
- 例子：runner_problems("cases_add.json", {"載入": "error: expected ';'"}, "ZHIYI_STUB") -> [{"file": "cases_add.json", "case": None, "name": None, "reason": "load_failed", "detail": "error: expected ';'"}]; runner_problems("cases_add.json", {"題": [{"名字": "a", "給了": "panic: ZHIYI_STUB"}, {"名字": "b", "給了": "TypeError: bad arg"}]}, "ZHIYI_STUB") -> [{"file": "cases_add.json", "case": 2, "name": "b", "reason": "did_not_reach_stub", "detail": "TypeError: bad arg"}]; runner_problems("cases_add.json", {"題": []}, "ZHIYI_STUB") -> []; runner_problems("cases_add.json", {}, "ZHIYI_STUB") -> []

## Requirement Coverage
- 1: case_file_problems, file_problems, data_problems, list_problems, case_problem, missing_keys, make_problem
  - missing -> missing_file, then the next name: file_problems
  - bad_json -> bad_json with detail = the error text, then the next name: file_problems
  - data is not a dict -> not_object: data_problems
  - wrong 函式 -> wrong_function_name with detail = repr, and checking continues: data_problems
  - 題 is not a list -> cases_not_list: data_problems
  - fewer than 2 cases -> too_few_cases with detail = the count, and the items are still checked: list_problems
  - item checks (case_not_object / case_missing_keys joined by ", " / args_not_list, at most one per item): case_problem, missing_keys
  - names checked in fn_names order: case_file_problems
- 2: runner_problems, make_problem
  - 載入 present -> exactly one load_failed with case None and detail = the 載入 text: runner_problems
  - a row whose 給了 lacks the marker -> did_not_reach_stub with name = 名字 and detail = 給了; a row containing the marker is fine: runner_problems
