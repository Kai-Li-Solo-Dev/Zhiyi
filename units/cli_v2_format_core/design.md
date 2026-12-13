## Shared Types
No shared structs/enums/traits needed. All functions accept and return JSON-serializable values (`dict`, `list`, `str`, `bool`, `int`, `None`). `import json` is the only import.

## Functions

### extract_gear_signal
- 拿到：`output: str | None | any`（gear 串流輸出文字；可能 None 或非字串）
- 交出：`dict`，鍵為 `next_line`（str）與 `human_decision`（bool）
- 要做的事：若 `not isinstance(output, str)` 則直接回傳 `{"next_line": "", "human_decision": False}`；令 `human_decision = "[HUMAN_DECISION]" in output`；令 `next_line = ""`；用 `for line in reversed(output.splitlines())` 反向掃描，對每行取 `stripped = line.strip()`，若 `stripped.startswith("Next:")` 則令 `next_line = stripped[len("Next:"):].strip()` 並 `break`（只取反向遇到的第一條）；回傳 `{"next_line": next_line, "human_decision": human_decision}`。
- 例子：`extract_gear_signal("foo\nNext: zhiyi run u1\nbar")` -> `{"next_line": "zhiyi run u1", "human_decision": False}`；`extract_gear_signal("Next: a\nNext: b")` -> `{"next_line": "b", "human_decision": False}`；`extract_gear_signal("[HUMAN_DECISION] pick one")` -> `{"next_line": "", "human_decision": True}`；`extract_gear_signal(None)` -> `{"next_line": "", "human_decision": False}`。

### build_gear_block_result
- 拿到：`unit_rel: str`、`cmd_name: str`、`llm: str`、`brief: str`、`human_decision: bool`、`gear_next: str | None | any`、`lines: list[str]`
- 交出：`dict`（fail-closed BLOCK 的 `CommandResult`）
- 要做的事：令 `owner = "MAINTAINER" if (cmd_name == "check-prep" or bool(human_decision)) else "ARCHITECT"`；令 `headline = f"Stopped fail-closed at `{cmd_name}` ([HUMAN_DECISION])" if bool(human_decision) else f"Stopped fail-closed at `{cmd_name}`"`；令 `code = "GEAR_" + cmd_name.upper().replace("-", "_")`；令 `out_lines = list(lines) + [f"  ✗ {cmd_name:<14} [{llm:<13}] -> BLOCKED"]`；令 `next_cmd = gear_next if (isinstance(gear_next, str) and gear_next) else f"zhiyi status {unit_rel}"`；回傳 `{"command": "run", "target": unit_rel, "passed": False, "exit_code": 1, "owner": owner, "llm": llm, "headline": headline, "lines": out_lines, "errors": [{"code": code, "message": brief}], "next": next_cmd}`。
- 例子：`build_gear_block_result("u1", "check-prep", "zero-LLM", "missing spec", False, "", [])` -> `{"command": "run", "target": "u1", "passed": False, "exit_code": 1, "owner": "MAINTAINER", "llm": "zero-LLM", "headline": "Stopped fail-closed at `check-prep`", "lines": ["  ✗ check-prep     [zero-LLM    ] -> BLOCKED"], "errors": [{"code": "GEAR_CHECK_PREP", "message": "missing spec"}], "next": "zhiyi status u1"}`；`build_gear_block_result("u2", "audit", "mixed", "bad", True, "zhiyi run u2", [])` -> owner `"MAINTAINER"`、headline `"Stopped fail-closed at `audit` ([HUMAN_DECISION])"`、next `"zhiyi run u2"`。

### _format_verify_steps
- 拿到：`step_results: list[dict]`（每項 `{"label": str, "ok": bool, "brief": str}`）
- 交出：`dict`，鍵為 `lines`（list[str]）與 `errors`（list[dict]）；每個 error dict 的鍵為 `code`（str）與 `message`（str）
- 要做的事：初始化 `lines = []`、`errors = []`；用 `for step in step_results` 逐項處理：令 `label = step.get("label", "")`、`ok = bool(step.get("ok"))`、`brief = step.get("brief", "")`；令 `mark = "✓" if ok else "✗"`；`lines.append(f"  {mark} [zero-LLM] {label:<14} -> {brief}")`；若 `not ok` 則 `errors.append({"code": "STEP_" + label.upper().replace(" ", "_").replace("-", "_"), "message": brief})`；回傳 `{"lines": lines, "errors": errors}`。
- 例子：`_format_verify_steps([{"label": "scope check", "ok": True, "brief": "ok"}, {"label": "check-repo", "ok": False, "brief": "dirty"}])` -> `{"lines": ["  ✓ [zero-LLM] scope check    -> ok", "  ✗ [zero-LLM] check-repo     -> dirty"], "errors": [{"code": "STEP_CHECK_REPO", "message": "dirty"}]}`；`_format_verify_steps([])` -> `{"lines": [], "errors": []}`。

### build_verify_result
- 拿到：`repo_name: str`、`target_arg: str`、`step_results: list[dict]`、`no_llm: bool`
- 交出：`dict`（verify 的 `CommandResult`）；其中 `errors` 為 list[dict]，每個 error dict 的鍵為 `code`（str）與 `message`（str）
- 要做的事：呼叫 `_format_verify_steps(step_results)` 取得 `fmt`，令 `lines = fmt["lines"]`、`errors = fmt["errors"]`；令 `all_ok = len(errors) == 0`；用單一 `if all_ok:` / `else:` 一次解包四個值：`all_ok` 為 True 時 `exit_code, owner, headline, next_cmd = 0, "", "All zero-LLM checks passed", f"zhiyi gate diff {target_arg}"`，否則 `exit_code, owner, headline, next_cmd = 1, "MAINTAINER", "Blocked by deterministic pre-PR check(s)", f"zhiyi check-repo {target_arg}"`；再用單一 `if no_llm:` / `else:` 一次解包兩個值：`no_llm` 為 True 時 `llm, blind_spots = "zero-LLM", ["semantic cross-file diff review skipped (--no-llm)"]`，否則 `llm, blind_spots = "mixed", []`；回傳 `{"command": "verify", "target": repo_name, "passed": all_ok, "exit_code": exit_code, "owner": owner, "llm": llm, "headline": headline, "lines": lines, "errors": errors, "blind_spots": blind_spots, "next": next_cmd}`。
- 例子：`build_verify_result("repo", ".", [{"label": "scope check", "ok": True, "brief": "ok"}], True)` -> `{"command": "verify", "target": "repo", "passed": True, "exit_code": 0, "owner": "", "llm": "zero-LLM", "headline": "All zero-LLM checks passed", "lines": ["  ✓ [zero-LLM] scope check    -> ok"], "errors": [], "blind_spots": ["semantic cross-file diff review skipped (--no-llm)"], "next": "zhiyi gate diff ."}`；`build_verify_result("repo", "src", [{"label": "check-repo", "ok": False, "brief": "dirty"}], False)` -> passed False、exit_code 1、owner `"MAINTAINER"`、llm `"mixed"`、headline `"Blocked by deterministic pre-PR check(s)"`、blind_spots `[]`、next `"zhiyi check-repo src"`、errors `[{"code": "STEP_CHECK_REPO", "message": "dirty"}]`。

### build_setup_result
- 拿到：`preset: str`、`cfg_path: str`、`roles: list[str]`、`gate_on: bool`、`doctor_ok: bool`
- 交出：`dict`（setup 的 `CommandResult`）
- 要做的事：令 `doc_summary = "PASS" if doctor_ok else "WARN/FAIL (run `zhiyi doctor`)"`；令 `gate_line = f"enabled ({preset})" if gate_on else "skipped"`；令 `lines = [f"  Config file : {cfg_path}", f"  Core roles  : architect, auditor, builder -> {preset}", f"  Overall gate: {gate_line}", f"  Doctor check: {doc_summary}"]`；令 `next_cmd = "zhiyi status ." if doctor_ok else "zhiyi doctor"`；回傳 `{"command": "setup", "target": preset, "passed": True, "exit_code": 0, "llm": "zero-LLM", "headline": f"Wrote {len(roles)} role slot(s) into zhiyi.toml", "lines": lines, "next": next_cmd}`。
- 例子：`build_setup_result("balanced", "zhiyi.toml", ["architect", "auditor", "builder"], True, True)` -> `{"command": "setup", "target": "balanced", "passed": True, "exit_code": 0, "llm": "zero-LLM", "headline": "Wrote 3 role slot(s) into zhiyi.toml", "lines": ["  Config file : zhiyi.toml", "  Core roles  : architect, auditor, builder -> balanced", "  Overall gate: enabled (balanced)", "  Doctor check: PASS"], "next": "zhiyi status ."}`；`build_setup_result("p", "c.toml", ["architect"], False, False)` -> gate_line `"skipped"`、doc_summary `"WARN/FAIL (run `zhiyi doctor`)"`、next `"zhiyi doctor"`、headline `"Wrote 1 role slot(s) into zhiyi.toml"`。

### format_dry_run_plan
- 拿到：`command: str`、`target: str`、`lines: list[str]`、`next_cmd: str`、`as_json: bool`
- 交出：`str`（`[PLAN]` 文字或 JSON 字串）
- 要做的事：若 `as_json` 為 True，回傳 `json.dumps({"command": command, "target": target, "passed": True, "exit_code": 0, "owner": None, "llm": "zero-LLM", "headline": "DRY-RUN plan (no actions executed)", "errors": [], "blind_spots": ["dry-run: no actions executed"], "report_path": None, "next": next_cmd or None}, indent=2, ensure_ascii=False)`；否則回傳 `"\n".join([f"[PLAN] {command} {target} [dry-run]", *lines, f"Next: {next_cmd}"])`。
- 例子：`format_dry_run_plan("run", "u1", ["  step a"], "zhiyi run u1", False)` -> `"[PLAN] run u1 [dry-run]\n  step a\nNext: zhiyi run u1"`；`format_dry_run_plan("run", "u1", [], "", True)` -> 以 `json.loads` 解析後 `next` 為 `None`、`headline` 為 `"DRY-RUN plan (no actions executed)"`、`blind_spots` 為 `["dry-run: no actions executed"]`、`owner` 為 `None`、`report_path` 為 `None`。

## Requirement Coverage
- 1: extract_gear_signal
- 2: build_gear_block_result
- 3: _format_verify_steps, build_verify_result
- 4: build_setup_result
- 5: format_dry_run_plan
