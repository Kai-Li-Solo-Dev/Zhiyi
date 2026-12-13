## Unit: cli_status_core

Pure, zero-I/O helpers for unit stage reconciliation, run-log parsing, Next-command calculation, and ordered fail-closed gear planning.

### _is_valid_manifest
- 拿到：sha: str | None | any
- 交出：bool
- 要做的事：if not isinstance(sha, str): return False; if len(sha) != 64: return False; for ch in sha: if ch not in "0123456789abcdefABCDEF": return False; return True.
- 例子：`_is_valid_manifest("a"*64)` -> `True`; `_is_valid_manifest("a"*63)` -> `False`; `_is_valid_manifest(None)` -> `False`; `_is_valid_manifest("g"*64)` -> `False`.

### _reconcile_one_stage
- 拿到：stage: dict, active_rebuild: bool, valid_manifest: bool
- 交出：dict (shallow copy of stage)
- 要做的事：out = dict(stage); if not valid_manifest: return out; if active_rebuild: return out; if out.get("key") not in ("kp2a", "kp3"): return out; if out.get("status") == "pass": return out; out["status"] = "pass"; out["summary"] = "Verified via .build_manifest.json"; out["error"] = None; return out.
- 例子：`_reconcile_one_stage({"key":"kp2a","status":"fail","summary":"x","error":{"a":1}}, False, True)` -> `{"key":"kp2a","status":"pass","summary":"Verified via .build_manifest.json","error":None}`; `_reconcile_one_stage({"key":"kp1","status":"pass"}, False, True)` -> `{"key":"kp1","status":"pass"}`; `_reconcile_one_stage({"key":"kp2a","status":"fail"}, True, True)` -> `{"key":"kp2a","status":"fail"}`.

### reconcile_unit_stages
- 拿到：stages: list[dict], manifest_sha256: str | None | any, manifest_mtime: float, log_mtime: float
- 交出：list[dict]
- 要做的事：valid = _is_valid_manifest(manifest_sha256); active = log_mtime > manifest_mtime + 1.0; return [_reconcile_one_stage(s, active, valid) for s in stages].
- 例子：`reconcile_unit_stages([{"key":"kp1","status":"pass"},{"key":"kp2a","status":"fail","summary":"x","error":{"a":1}},{"key":"kp3","status":"fail"}], "a"*64, 100.0, 50.0)` -> `[{"key":"kp1","status":"pass"},{"key":"kp2a","status":"pass","summary":"Verified via .build_manifest.json","error":None},{"key":"kp3","status":"pass","summary":"Verified via .build_manifest.json","error":None}]`; `reconcile_unit_stages([{"key":"kp2a","status":"fail"}], "a"*64, 100.0, 200.0)` -> `[{"key":"kp2a","status":"fail"}]`; `reconcile_unit_stages([{"key":"kp2a","status":"fail"}], "bad", 100.0, 50.0)` -> `[{"key":"kp2a","status":"fail"}]`.

### _parse_json_dict
- 拿到：line: str | None | any
- 交出：dict | None
- 要做的事：if not isinstance(line, str): return None; text = line.strip(); if not text: return None; try: obj = json.loads(text) except (ValueError, TypeError): return None; if not isinstance(obj, dict): return None; return obj.
- 例子：`_parse_json_dict('{"a":1}')` -> `{"a":1}`; `_parse_json_dict("")` -> `None`; `_parse_json_dict("[]")` -> `None`; `_parse_json_dict("not json")` -> `None`; `_parse_json_dict(None)` -> `None`.

### _extract_row_fields
- 拿到：obj: dict
- 交出：dict | None — `{"fn": str, "passed": bool}` or `None`
- 要做的事：fn = obj.get("函式")；if not (isinstance(fn, str) and fn): fn = obj.get("fn")；if not (isinstance(fn, str) and fn): return None；passed = bool(obj["全過"]) if "全過" in obj else bool(obj.get("passed", False))（單一三元式，避免 if/elif 鏈）；return {"fn": fn, "passed": passed}。
- 例子：`_extract_row_fields({"函式":"foo","全過":True})` -> `{"fn":"foo","passed":True}`; `_extract_row_fields({"fn":"bar"})` -> `{"fn":"bar","passed":False}`; `_extract_row_fields({"函式":"","fn":"baz","passed":True})` -> `{"fn":"baz","passed":True}`; `_extract_row_fields({})` -> `None`。

### parse_run_log_lines
- 拿到：lines: list[str]
- 交出：dict[str, dict]
- 要做的事：result = {}; for line in lines: obj = _parse_json_dict(line); if obj is None: continue; row = _extract_row_fields(obj); if row is None: continue; fn = row["fn"]; entry = result.get(fn); if entry is None: entry = {"sent": 0, "passed": False, "drift": False}; entry["sent"] += 1; entry["passed"] = row["passed"]; entry["drift"] = entry["sent"] >= 4; result[fn] = entry; return result.
- 例子：`parse_run_log_lines(['{"函式":"foo","全過":true}', '{"fn":"foo","passed":false}', '{"函式":"bar","全過":true}'])` -> `{"foo":{"sent":2,"passed":False,"drift":False},"bar":{"sent":1,"passed":True,"drift":False}}`; `parse_run_log_lines(['{"函式":"foo","全過":true}','{"函式":"foo","全過":true}','{"函式":"foo","全過":true}','{"函式":"foo","全過":true}'])` -> `{"foo":{"sent":4,"passed":True,"drift":True}}`; `parse_run_log_lines(['{"函式":"","fn":"baz","passed":true}'])` -> `{"baz":{"sent":1,"passed":True,"drift":False}}`; `parse_run_log_lines([])` -> `{}`.

### _kp3_command
- 拿到：unit_rel: str, stage: dict
- 交出：str
- 要做的事：if stage.get("status") != "fail": return f"zhiyi build-unit {unit_rel}"; err = stage.get("error"); headline = err.get("headline", "") if isinstance(err, dict) else ""; if not isinstance(headline, str): headline = ""; idx = headline.find(":"); m = re.search(r"[A-Za-z_][A-Za-z0-9_]*", headline[idx+1:]) if idx >= 0 else None; if m is None: return f"zhiyi build-unit {unit_rel}"; return f"zhiyi architect {unit_rel} --only {m.group(0)}".
- 例子：`_kp3_command("u", {"status":"fail","error":{"headline":"TypeError: foo_bar failed"}})` -> `"zhiyi architect u --only foo_bar"`; `_kp3_command("u", {"status":"fail","error":{"headline":"no colon"}})` -> `"zhiyi build-unit u"`; `_kp3_command("u", {"status":"pass"})` -> `"zhiyi build-unit u"`; `_kp3_command("u", {"status":"fail","error":None})` -> `"zhiyi build-unit u"`.

### compute_next_command
- 拿到：unit_rel: str, stages: list[dict]
- 交出：str
- 要做的事：lookup = {s.get("key"): s for s in stages if isinstance(s, dict)}；simple = {"kp1": "check-prep", "arch": "architect", "kp2a": "check-design", "kp2b": "audit", "kp4": "build"}（僅查表）；依正規順序 for key in ("kp1", "arch", "kp2a", "kp2b", "kp3", "kp4")：st = lookup.get(key, {})（缺失 stage 以空 dict 代入，其 status 為 None 即視同未通過）；if st.get("status") == "pass": continue；if key == "kp3": return _kp3_command(unit_rel, st)；return f"zhiyi {simple[key]} {unit_rel}"；迴圈跑完（6 個 stage 全部 status == "pass"）則 return "zhiyi verify ."。
- 例子：`compute_next_command("u", [{"key":"kp1","status":"pass"},{"key":"arch","status":"pass"},{"key":"kp2a","status":"fail"}])` -> `"zhiyi check-design u"`；`compute_next_command("u", [{"key":"kp1","status":"pass"},{"key":"kp2a","status":"pass"},{"key":"kp2b","status":"pass"}])` -> `"zhiyi architect u"`（亂序且缺 `arch`：缺失的 `arch` 視為未通過，正規順序中 `arch` 排在 `kp2a` 之前，故回傳 architect 而非 check-design）；`compute_next_command("u", [])` -> `"zhiyi check-prep u"`；`compute_next_command("u", [{"key":"kp1","status":"pass"},{"key":"arch","status":"pass"},{"key":"kp2a","status":"pass"},{"key":"kp2b","status":"pass"},{"key":"kp3","status":"pass"},{"key":"kp4","status":"pass"}])` -> `"zhiyi verify ."`；`compute_next_command("u", [{"key":"kp1","status":"pass"},{"key":"arch","status":"pass"},{"key":"kp2a","status":"pass"},{"key":"kp2b","status":"pass"},{"key":"kp3","status":"fail","error":{"headline":"TypeError: foo_bar failed"}}])` -> `"zhiyi architect u --only foo_bar"`。

### _build_steps
- 拿到：stages: list[dict], stop_after: str
- 交出：list[dict]
- 要做的事：gears = [("kp1", "check-prep", "zero-LLM"), ("arch", "architect", "LLM:architect"), ("kp2a", "check-design", "zero-LLM"), ("kp2b", "audit", "LLM:auditor"), ("kp3", "build-unit", "LLM:builder"), ("kp4", "build", "zero-LLM")]; lookup = {s.get("key"): s for s in stages}; steps = []; for key, cmd, llm in gears: st = lookup.get(key) or {}; stt = st.get("status", ""); steps.append({"key": key, "command": cmd, "llm": llm, "status": stt, "action": "skip" if stt == "pass" else "run", "pause": stop_after == cmd}); if stop_after == cmd: break; return steps.
- 例子：`_build_steps([{"key":"kp1","status":"pass"},{"key":"arch","status":"fail"}], "architect")` -> `[{"key":"kp1","command":"check-prep","llm":"zero-LLM","status":"pass","action":"skip","pause":False},{"key":"arch","command":"architect","llm":"LLM:architect","status":"fail","action":"run","pause":True}]`; `_build_steps([], "")` -> all 6 steps with `status` `""`, `action` `"run"`, `pause` `False`.

### _paused_before
- 拿到：stages: list[dict], stop_after: str
- 交出：str
- 要做的事：gears = [("kp1", "check-prep"), ("arch", "architect"), ("kp2a", "check-design"), ("kp2b", "audit"), ("kp3", "build-unit"), ("kp4", "build")]；cmds = list(dict(gears).values())（不用 comprehension）；if stop_after not in cmds: return ""；idx = cmds.index(stop_after)；lookup = {s.get("key"): s for s in stages}（單層 comprehension，無巢狀）；for key, cmd in gears[idx+1:]: if lookup.get(key, {}).get("status") != "pass": return cmd；return ""。
- 例子：`_paused_before([{"key":"kp1","status":"pass"},{"key":"arch","status":"pass"},{"key":"kp2a","status":"fail"}], "architect")` -> `"check-design"`; `_paused_before([], "")` -> `""`; `_paused_before([{"key":"kp1","status":"pass"},{"key":"arch","status":"pass"},{"key":"kp2a","status":"pass"},{"key":"kp2b","status":"pass"},{"key":"kp3","status":"pass"},{"key":"kp4","status":"pass"}], "build")` -> `""`。

### _select_plan_next
- 拿到：unit_rel: str, first_todo: str, paused_before: str
- 交出：str
- 要做的事：if first_todo: return f"zhiyi {first_todo} {unit_rel}"; if paused_before: return f"zhiyi {paused_before} {unit_rel}"; return "zhiyi verify .".
- 例子：`_select_plan_next("u", "architect", "check-design")` -> `"zhiyi architect u"`; `_select_plan_next("u", "", "check-design")` -> `"zhiyi check-design u"`; `_select_plan_next("u", "", "")` -> `"zhiyi verify ."`.

### plan_gear_run
- 拿到：unit_rel: str, stages: list[dict], stop_after: str
- 交出：dict
- 要做的事：steps = _build_steps(stages, stop_after); first_todo = ""; for s in steps: if s["action"] == "run": first_todo = s["command"]; break; paused_before = _paused_before(stages, stop_after); next_cmd = _select_plan_next(unit_rel, first_todo, paused_before); return {"steps": steps, "first_todo": first_todo, "paused_before": paused_before, "next_cmd": next_cmd}.
- 例子：`plan_gear_run("u", [{"key":"kp1","status":"pass"},{"key":"arch","status":"fail"}], "architect")` -> `{"steps":[{"key":"kp1","command":"check-prep","llm":"zero-LLM","status":"pass","action":"skip","pause":False},{"key":"arch","command":"architect","llm":"LLM:architect","status":"fail","action":"run","pause":True}],"first_todo":"architect","paused_before":"check-design","next_cmd":"zhiyi architect u"}`; `plan_gear_run("u", [{"key":"kp1","status":"pass"},{"key":"arch","status":"pass"},{"key":"kp2a","status":"pass"},{"key":"kp2b","status":"pass"},{"key":"kp3","status":"pass"},{"key":"kp4","status":"pass"}], "")` -> `{"steps":[all 6 with action "skip" and pause False],"first_todo":"","paused_before":"","next_cmd":"zhiyi verify ."}`.

## Requirement Coverage
- 1: reconcile_unit_stages, _is_valid_manifest, _reconcile_one_stage
- 2: parse_run_log_lines, _parse_json_dict, _extract_row_fields
- 3: compute_next_command, _kp3_command
- 4: plan_gear_run, _build_steps, _paused_before, _select_plan_next
