# scope_core Design

Pure, stateless Python 3.12+ core for Zhiyi's change-boundary guard. No filesystem/subprocess I/O. Only `json` and `re` from stdlib.

### _normalize_scope_path

- 拿到：`path: str` — 原始路徑字串（可能含前後空白、反斜線、前導 `./` 或 `/`）。
- 交出：`str` — 正規化後的路徑；若輸入全為空白則回傳空字串 `""`。
- 要做的事：
  1. 若 `not path`（含 `None` 或空字串）：`return ""`；
  2. `s = path.strip()` 去除前後空白；
  3. `s = s.replace("\\", "/")` 將所有反斜線換成斜線；
  4. `s = re.sub(r"^(?:\./)+", "", s)` 移除開頭重複的 `./`；
  5. `return s.lstrip("/")` 移除開頭所有 `/`。
- 例子：
  - `_normalize_scope_path("  ./src\\app.py  ")` → `"src/app.py"`
  - `_normalize_scope_path("/src/legacy/")` → `"src/legacy/"`
  - `_normalize_scope_path("././a/b")` → `"a/b"`
  - `_normalize_scope_path("   ")` → `""`

### _scope_glob_to_regex

- 拿到：`pattern: str` — 已正規化的非空 glob 樣式。
- 交出：`str` — 對應的 regex 字串（未加錨點；由呼叫端用 `re.fullmatch` 比對）。
- 要做的事：
  1. `tokens = re.findall(r"\*\*/|\*\*|\*|\?|.", pattern, re.DOTALL)` 依序切成 token（`**/` 優先於 `**` 優先於 `*`，其餘單一字元各自成 token）；
  2. 建立對照 dict：`{"**/": "(?:[^/]+/)*", "**": ".*", "*": "[^/]*", "?": "[^/]"}`；
  3. `return "".join(mapping.get(t, re.escape(t)) for t in tokens)` — 對照表有的用對照值，其餘用 `re.escape` 逐字轉義（`.`、`+`、`(`、`[` 等全部字面化）。
- 例子：
  - `_scope_glob_to_regex("src/*.py")` → `"src/[^/]*\.py"`
  - `_scope_glob_to_regex("**/*.py")` → `"(?:[^/]+/)*[^/]*\.py"`
  - `_scope_glob_to_regex("a?b")` → `"a[^/]b"`
  - `_scope_glob_to_regex("src/**")` → `"src/.*"`

### match_scope_pattern

- 拿到：`path: str`, `pattern: str`。
- 交出：`bool` — 路徑是否符合樣式。
- 要做的事：
  1. `p = _normalize_scope_path(path)`；`pat = _normalize_scope_path(pattern)`；
  2. 若 `not p or not pat`：`return False`；
  3. 若 `pat.endswith("/")`：`pat = pat + "**"`（尾端 `/` 代表目錄前綴，等價附加 `**`）；
  4. `return re.fullmatch(_scope_glob_to_regex(pat), p) is not None`（`re.fullmatch` 預設大小寫敏感，故 `Src/App.py` 不匹配 `src/app.py`）。
- 例子：
  - `match_scope_pattern("src/app.py", "src/*.py")` → `True`
  - `match_scope_pattern("src/legacy/auth.py", "src/*.py")` → `False`
  - `match_scope_pattern("src/legacy/auth.py", "src/legacy/")` → `True`
  - `match_scope_pattern("src/legacy/a/b.py", "src/legacy/")` → `True`
  - `match_scope_pattern("Src/App.py", "src/app.py")` → `False`
  - `match_scope_pattern("a/b/c.py", "**/*.py")` → `True`
  - `match_scope_pattern("", "src/*")` → `False`

### check_paths

- 拿到：`touched: list[str]`, `allow: list[str]`, `forbid: list[str]`。
- 交出：`dict` — `{"ok": bool, "forbidden": list[str], "out_of_scope": list[str]}`。
- 要做的事：
  1. `touched, allow, forbid = map(lambda x: x or [], (touched, allow, forbid))` — 將可能為 `None` 的輸入轉為空列表；
  2. `paths = sorted(set(filter(None, map(_normalize_scope_path, touched))))` — 逐項正規化、丟棄空字串、去重、升冪排序；
  3. `forbidden = list(filter(lambda p: any(map(lambda pat: match_scope_pattern(p, pat), forbid)), paths))` — 對每個 path，若匹配任一 forbid 樣式則列入 forbidden（空白樣式經 `match_scope_pattern` 正規化為空後天然不匹配，等效忽略）；
  4. `clean_allow = list(filter(str.strip, allow))`；初始化 `out = []`；
  5. 若 `clean_allow` 非空（白名單模式），計算 `out = list(filter(lambda p: p not in forbidden and not any(map(lambda pat: match_scope_pattern(p, pat), clean_allow)), paths))`；否則（`clean_allow` 為空＝黑名單模式）**不執行篩選，`out` 保持 `[]`**；
  6. `return {"ok": not forbidden and not out, "forbidden": forbidden, "out_of_scope": out}`。
- 例子：
  - `check_paths(["src/app.py", "src/sub/helper.py", "src/legacy/auth.py"], ["units/sync_core/**", "src/*.py"], ["src/legacy/**"])` → `{"ok": False, "forbidden": ["src/legacy/auth.py"], "out_of_scope": ["src/sub/helper.py"]}`
  - `check_paths(["a.py", "b/c.py"], [], ["b/**"])` → `{"ok": False, "forbidden": ["b/c.py"], "out_of_scope": []}`
  - `check_paths(["src/app.py"], ["src/*.py"], [])` → `{"ok": True, "forbidden": [], "out_of_scope": []}`

### parse_name_status_z

- 拿到：`raw_text: str`（NUL 分隔的 git diff --name-status -z -M -C 原始輸出）。
- 交出：`list[str]` — 所有非空路徑（rename/copy 保留 src 與 dst）。
- 要做的事：
  1. `tokens = list(filter(None, (raw_text or "").split("\0")))` — 若 `raw_text` 為 `None` 視為空字串，以 NUL 切分並丟棄空字串（含結尾空字串）；
  2. `paths = []`；`i = 0`；
  3. 重複當 `i < len(tokens)`：`status = tokens[i]`；`step = 3 if status[0] in ("R", "C") else 2`；`paths.extend(tokens[i+1:i+step])`；`i += step`；
  4. `return paths`。
- 例子：
  - `parse_name_status_z("M\0a.py\0")` → `["a.py"]`
  - `parse_name_status_z("R100\0old.py\0new.py\0")` → `["old.py", "new.py"]`
  - `parse_name_status_z("A\0x\0C75\0s\0d\0")` → `["x", "s", "d"]`
  - `parse_name_status_z("")` → `[]`

### _safe_json_loads

- 拿到：`line: str` — 一行 JSONL 文字。
- 交出：`dict | None` — 解析成功且為 dict 時回傳該 dict；空白/格式錯誤/非 dict/None 時回傳 `None`。
- 要做的事：
  1. `try: value = json.loads(line)`；`except (ValueError, TypeError): return None`；
  2. `return value if isinstance(value, dict) else None`。
- 例子：
  - `_safe_json_loads('{"a": 1, "b": 2, "level": "FLAG"}')` → `{"a": 1, "b": 2, "level": "FLAG"}`
  - `_safe_json_loads("not json")` → `None`
  - `_safe_json_loads("[1, 2]")` → `None`
  - `_safe_json_loads("")` → `None`

### extract_recent_alerts

- 拿到：`jsonl_lines: list[str]`, `limit: int`。
- 交出：`list[dict]` — 最近 `limit` 筆 FLAG/BLOCK 事件（依原始順序）。
- 要做的事：
  1. 若 `limit <= 0`：`return []`；
  2. `alerts = []`；
  3. 用 `for event in filter(None, map(_safe_json_loads, jsonl_lines or ())):` 逐一取得有效 dict（空白/壞 JSON/非 dict/None 皆已濾掉）；
  4. 若 `event.get("action") == "scope_set"`：`alerts = []`（重置，不附加）；
  5. 否則若（`elif`）`event.get("level") in ("FLAG", "BLOCK")`：`alerts.append(event)`；
  6. `return alerts[-limit:]`。
- 例子：
  - `extract_recent_alerts(['{"id":1,"level":"FLAG","p":"a"}', '{"id":2,"level":"BLOCK","p":"b"}'], 5)` → `[{"id": 1, "level": "FLAG", "p": "a"}, {"id": 2, "level": "BLOCK", "p": "b"}]`
  - `extract_recent_alerts(['{"level":"FLAG"}', '{"action":"scope_set"}', '{"level":"BLOCK"}'], 5)` → `[{"level": "BLOCK"}]`
  - `extract_recent_alerts(['{"level":"FLAG","i":1}', '{"level":"FLAG","i":2}'], 1)` → `[{"level": "FLAG", "i": 2}]`
  - `extract_recent_alerts(['{"level":"FLAG"}'], 0)` → `[]`

### format_violation_msg

- 拿到：`prefix: str`, `result: dict`。
- 交出：`str`。
- 要做的事：
  1. `data = result or {}`；`forbidden = data.get("forbidden") or []`；`out_of_scope = data.get("out_of_scope") or []`；
  2. `parts = []`；若 `forbidden` 非空：`parts.append("forbidden: " + ", ".join(forbidden))`；若 `out_of_scope` 非空：`parts.append("out-of-scope: " + ", ".join(out_of_scope))`；
  3. `return f"{prefix} Scope boundary violated ({'; '.join(parts)})"`。
- 例子：
  - `format_violation_msg("[BLOCK]", {"forbidden": ["src/legacy/auth.py"], "out_of_scope": ["src/sub/helper.py"]})` → `"[BLOCK] Scope boundary violated (forbidden: src/legacy/auth.py; out-of-scope: src/sub/helper.py)"`
  - `format_violation_msg("[FLAG]", {"forbidden": [], "out_of_scope": ["b"]})` → `"[FLAG] Scope boundary violated (out-of-scope: b)"`
  - `format_violation_msg("[FLAG]", {})` → `"[FLAG] Scope boundary violated ()"`

## Requirement Coverage

- 1: `_normalize_scope_path`, `_scope_glob_to_regex`, `match_scope_pattern`
- 2: `check_paths`
- 3: `parse_name_status_z`
- 4: `_safe_json_loads`, `extract_recent_alerts`
- 5: `format_violation_msg`
