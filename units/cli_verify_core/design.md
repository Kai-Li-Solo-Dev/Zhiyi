# cli_verify_core Design

## Functions

### _nonempty_lines
- 拿到：text: str | None | any（任何 JSON 可序列化值；非 str 視為沒有行）
- 交出：list[str]（每行去除首尾空白後的非空行，保持原順序）
- 要做的事：若 not isinstance(text, str) 回傳 []；使用 text.splitlines() 逐行處理；對每行執行 line.strip()；只收集 strip 後非空字串；用 list comprehension 回傳該 list（不要對 text 整體 strip）。
- 例子：text="  [PASS] ok \n\n VERDICT: PASS " -> ["[PASS] ok", "VERDICT: PASS"]；text=None -> []；text="\n  \n" -> []；text="  a  " -> ["a"]。

### is_audit_pass
- 拿到：text: str | None | any（KP2b 審計輸出文字；可能 None 或非字串）
- 交出：bool
- 要做的事：若 not isinstance(text, str) 回傳 False；呼叫 _nonempty_lines(text) 取得 lines；若 lines 為空回傳 False；first = lines[0]；若 first.startswith("[PASS]") 或 first.upper().startswith("VERDICT: PASS") 回傳 True；回傳 any(re.fullmatch(r"VERDICT:\s*PASS", line, re.IGNORECASE) is not None for line in lines)。
- 例子："[PASS] done" -> True；"  \nVERDICT: PASS" -> True；"x\nVERDICT:   PASS" -> True（由 fullmatch 捕捉）；"x\nverdict: pass" -> True（由 fullmatch 捕捉）；"PASS" -> False；None -> False；"{...}" -> False。

### _pick_raw
- 拿到：stdout: str | None | any, stderr: str | None | any
- 交出：str（已 strip 的 raw 字串；若無可用輸出則為空字串 ""）
- 要做的事：若 isinstance(stdout, str) 且 stdout.strip() 非空，回傳 stdout.strip()；否則若 isinstance(stderr, str)，回傳 stderr.strip()；否則回傳 ""。不可把只有空白的 stdout 當成有效輸出。
- 例子：(" hi \n", None) -> "hi"；("   ", "err\n") -> "err"；("", "  \n") -> ""；(None, 123) -> ""；("out", "err") -> "out"。

### _parse_json_obj
- 拿到：raw: str（已 strip 的字串；呼叫端保證為 str）
- 交出：dict | None（成功解析成 JSON object 時回傳該 dict，否則回傳 None）
- 要做的事：若 not raw.startswith("{") 回傳 None；嘗試 decoded = json.loads(raw)；若 json.loads 拋出 ValueError 或 TypeError 回傳 None；若 isinstance(decoded, dict) 回傳 decoded；否則回傳 None。支援任意 key（含非 ASCII，例如 key "鍵"），dict 的 key/value 原樣保留不做改寫。
- 例子：'{"summary":"ok"}' -> {"summary":"ok"}；'{"a":1}' -> {"a":1}；'{"鍵":"值"}' -> {"鍵":"值"}；'{"鍵":1,"b":2}' -> {"鍵":1,"b":2}；'[1,2]' -> None；'{bad' -> None；'plain text' -> None。

### _count_findings
- 拿到：obj: dict
- 交出：int（第一個 list 型 finding 容器之元素數量）
- 要做的事：依序檢查 key "errors", "issues", "findings"；對每個 key 取 value = obj.get(key)；若 isinstance(value, list) 立即回傳 len(value)；若三個都不是 list 回傳 0。
- 例子：{"errors":[1,2],"issues":[1]} -> 2；{"issues":["a"]} -> 1；{"findings":[]} -> 0；{} -> 0；{"errors":"x"} -> 0。

### _first_line_if_text
- 拿到：value: any（JSON 可序列化值）
- 交出：str | None
- 要做的事：若 not isinstance(value, str) 回傳 None；若 value == "" 回傳 None；回傳 value.splitlines()[0]。
- 例子："hello\nworld" -> "hello"；"\n" -> ""；"" -> None；123 -> None；["a"] -> None。

### _summarize_json_obj
- 拿到：obj: dict（已解析的 JSON object）
- 交出：str | None（找到可摘要欄位時回傳單行字串，否則回傳 None）
- 要做的事：summary = obj.get("summary")；text = summary.get("text") if isinstance(summary, dict) else summary（非字串 text 交由 _first_line_if_text 過濾）；for c in (text, obj.get("headline"))：line = _first_line_if_text(c)，若 line is not None 回傳 line；flag = obj.get("passed")，若 not isinstance(flag, bool) 則 flag = obj.get("ok")；若 not isinstance(flag, bool) 回傳 None；count = _count_findings(obj)；verdict = {True: "PASS", False: "FAIL"}[flag]（dict lookup，不用三元判斷，避免多一條分支）；回傳 f"{verdict} ({count} finding(s))"。
- 例子：{"summary":{"text":"all good\nmore"}} -> "all good"；{"summary":"ok\nmore"} -> "ok"；{"summary":{"text":123},"headline":"H\nx"} -> "H"；{"passed":True,"errors":[1,2]} -> "PASS (2 finding(s))"；{"ok":False,"issues":[]} -> "FAIL (0 finding(s))"；{"passed":"yes","ok":True} -> "PASS (0 finding(s))"；{"foo":1} -> None；{"summary":{"text":123}} -> None。

### summarize_subcmd_output
- 拿到：stdout: str | None | any, stderr: str | None | any
- 交出：str（單行摘要；無輸出時固定為 "(no output)"）
- 要做的事：raw = _pick_raw(stdout, stderr)；若 raw == "" 回傳 "(no output)"；obj = _parse_json_obj(raw)；若 obj is not None 則 line = _summarize_json_obj(obj)；若 line is not None 回傳 line；回傳 raw.splitlines()[0]。
- 例子：("{...}", "") 依 JSON 內容回傳摘要；("", "  \n") -> "(no output)"；("{\"summary\":{\"text\":\"done\\nmore\"}}", "") -> "done"；("{bad", "") -> "{bad"；("line1\nline2", "") -> "line1"；("", "stderr line") -> "stderr line"。

## Requirement Coverage
- 1: _nonempty_lines, is_audit_pass
- 2: _pick_raw, _parse_json_obj, _count_findings, _first_line_if_text, _summarize_json_obj, summarize_subcmd_output
