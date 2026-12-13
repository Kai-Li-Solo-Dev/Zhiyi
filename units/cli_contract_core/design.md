## cli_contract_core

### _parse_special
- 拿到：argv: list[str], known_cmds: list[str]
- 交出：dict | None
- 要做的事：first = (argv + [""])[0]（無分支取得首元素，空 argv 時為 ""）; base = {"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {}, "error": ""}（單一基底 dict，後續只改差異鍵）; if first in ("", "-h", "--help", "--gears"): base["flags"] = {"gears": "--gears" in argv}; return base; if first in ("-V", "--version"): base["action"] = "version"; return base; if first != "help": return None; if len(argv) == 1: return base; target = argv[1]; if target in known_cmds: base["command"] = target; return base; base.update({"ok": False, "exit_code": 2, "action": "error", "command": target, "error": f"Unknown command: {target}"}); return base.
- 例子：_parse_special([], ["setup"]) -> {"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {"gears": False}, "error": ""}; _parse_special(["-h","--gears"], ["setup"]) -> {"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {"gears": True}, "error": ""}; _parse_special(["--gears"], ["setup"]) -> {"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {"gears": True}, "error": ""}; _parse_special(["--help"], ["setup"]) -> {"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {"gears": False}, "error": ""}; _parse_special(["-V"], ["setup"]) -> {"ok": True, "exit_code": 0, "action": "version", "command": "", "positionals": [], "flags": {}, "error": ""}; _parse_special(["--version"], ["setup"]) -> {"ok": True, "exit_code": 0, "action": "version", "command": "", "positionals": [], "flags": {}, "error": ""}; _parse_special(["help"], ["setup"]) -> {"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {}, "error": ""}; _parse_special(["help","setup"], ["setup"]) -> {"ok": True, "exit_code": 0, "action": "help", "command": "setup", "positionals": [], "flags": {}, "error": ""}; _parse_special(["help","bogus"], ["setup"]) -> {"ok": False, "exit_code": 2, "action": "error", "command": "bogus", "positionals": [], "flags": {}, "error": "Unknown command: bogus"}; _parse_special(["run"], ["run"]) -> None; _parse_special(["run","--json"], ["run"]) -> None.

### _parse_command_args
- 拿到：cmd: str, tokens: list[str], value_flags: dict[str, list[str]]
- 交出：dict with keys ok, positionals, flags, error
- 要做的事：builtin = ("--json", "--no-llm", "--stamp", "--gears", "--dry-run"); vflags = value_flags.get(cmd, []); positionals = []; flags = {}; i = 0; while i < len(tokens): token = tokens[i]; if token in builtin: flags[token.lstrip("-").replace("-", "_")] = True; i += 1; elif token in vflags: if i + 1 >= len(tokens) return {"ok": False, "positionals": [], "flags": {}, "error": f"Missing value for {token}"}; flags[token.lstrip("-").replace("-", "_")] = tokens[i + 1]; i += 2; elif token.startswith("--"): return {"ok": False, "positionals": [], "flags": {}, "error": f"Unknown flag: {token}"}; else: positionals.append(token); i += 1; return {"ok": True, "positionals": positionals, "flags": flags, "error": ""}.
- 例子：_parse_command_args("run", ["--json","x"], {}) -> {"ok": True, "positionals": ["x"], "flags": {"json": True}, "error": ""}; _parse_command_args("run", ["--stop-after","2"], {"run":["--stop-after"]}) -> {"ok": True, "positionals": [], "flags": {"stop_after": "2"}, "error": ""}; _parse_command_args("run", ["--stop-after"], {"run":["--stop-after"]}) -> {"ok": False, "positionals": [], "flags": {}, "error": "Missing value for --stop-after"}; _parse_command_args("run", ["--bogus"], {}) -> {"ok": False, "positionals": [], "flags": {}, "error": "Unknown flag: --bogus"}; _parse_command_args("run", [], {}) -> {"ok": True, "positionals": [], "flags": {}, "error": ""}.

### parse_cli_argv
- 拿到：argv: list[str], known_cmds: list[str], value_flags: dict[str, list[str]]
- 交出：dict
- 要做的事：call _parse_special(argv, known_cmds); if result is not None return it; set cmd = argv[0]; if cmd not in known_cmds return {"ok": False, "exit_code": 2, "action": "error", "command": cmd, "positionals": [], "flags": {}, "error": f"Unknown command: {cmd}"}; if len(argv) >= 2 and argv[1] in ("-h", "--help") return {"ok": True, "exit_code": 0, "action": "help", "command": cmd, "positionals": [], "flags": {}, "error": ""}; call _parse_command_args(cmd, argv[1:], value_flags); if parsed["ok"] is False return {"ok": False, "exit_code": 2, "action": "error", "command": cmd, "positionals": [], "flags": {}, "error": parsed["error"]}; else return {"ok": True, "exit_code": 0, "action": "run", "command": cmd, "positionals": parsed["positionals"], "flags": parsed["flags"], "error": ""}.
- 例子：parse_cli_argv([], ["setup","status"], {}) -> {"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {"gears": False}, "error": ""}; parse_cli_argv(["--version"], ["setup"], {}) -> {"ok": True, "exit_code": 0, "action": "version", "command": "", "positionals": [], "flags": {}, "error": ""}; parse_cli_argv(["help","bogus"], ["setup"], {}) -> {"ok": False, "exit_code": 2, "action": "error", "command": "bogus", "positionals": [], "flags": {}, "error": "Unknown command: bogus"}; parse_cli_argv(["run","--stop-after","2","x"], ["run"], {"run":["--stop-after"]}) -> {"ok": True, "exit_code": 0, "action": "run", "command": "run", "positionals": ["x"], "flags": {"stop_after": "2"}, "error": ""}; parse_cli_argv(["run","--bogus"], ["run"], {}) -> {"ok": False, "exit_code": 2, "action": "error", "command": "run", "positionals": [], "flags": {}, "error": "Unknown flag: --bogus"}; parse_cli_argv(["run","--stop-after"], ["run"], {"run":["--stop-after"]}) -> {"ok": False, "exit_code": 2, "action": "error", "command": "run", "positionals": [], "flags": {}, "error": "Missing value for --stop-after"}.

### _str_field
- 拿到：raw: dict, key: str, default: str（三個參數皆為必填，呼叫端一律傳滿三個位置參數，例如 _str_field(raw, "owner", "")）
- 交出：str
- 要做的事：val = raw.get(key, default); if val is None return default; return str(val).
- 例子：_str_field({"a": None}, "a", "x") -> "x"; _str_field({}, "a", "") -> ""; _str_field({"a": 5}, "a", "") -> "5"; _str_field({"a": "hi"}, "a", "") -> "hi"; _str_field({"a": 0}, "a", "") -> "0"; _str_field({"a": ""}, "a", "zero-LLM") -> ""; _str_field({}, "llm", "zero-LLM") -> "zero-LLM".

### _clamp_exit_code
- 拿到：raw: dict, passed: bool
- 交出：int
- 要做的事：val = raw.get("exit_code"); if isinstance(val, bool) or not isinstance(val, int) return 0 if passed else 1; if val in (0, 1, 2, 3) return val; return 0 if passed else 1.
- 例子：_clamp_exit_code({"exit_code": 2}, True) -> 2; _clamp_exit_code({"exit_code": True}, True) -> 0; _clamp_exit_code({"exit_code": 9}, False) -> 1; _clamp_exit_code({}, True) -> 0; _clamp_exit_code({"exit_code": "1"}, False) -> 1.

### _norm_str_list
- 拿到：raw: dict, key: str
- 交出：list[str]
- 要做的事：val = raw.get(key); if not isinstance(val, list) return []; return [str(x) for x in val].
- 例子：_norm_str_list({"lines": ["a", 1]}, "lines") -> ["a", "1"]; _norm_str_list({}, "lines") -> []; _norm_str_list({"lines": "x"}, "lines") -> [].

### _norm_dict_list
- 拿到：raw: dict, key: str
- 交出：list[dict]
- 要做的事：val = raw.get(key); if not isinstance(val, list) return []; return [x for x in val if isinstance(x, dict)].
- 例子：_norm_dict_list({"errors": [{"code": "E"}, "x"]}, "errors") -> [{"code": "E"}]; _norm_dict_list({}, "errors") -> []; _norm_dict_list({"errors": None}, "errors") -> [].

### normalize_result
- 拿到：raw: dict
- 交出：dict
- 要做的事：if not isinstance(raw, dict) set raw = {}; passed = bool(raw.get("passed", True)); exit_code = _clamp_exit_code(raw, passed); command = _str_field(raw, "command"); if command == "status" and exit_code == 1: exit_code = 0; passed = True; llm = _str_field(raw, "llm", "zero-LLM") or "zero-LLM"; return {"command": command, "target": _str_field(raw, "target"), "passed": passed, "exit_code": exit_code, "owner": _str_field(raw, "owner"), "headline": _str_field(raw, "headline"), "report_path": _str_field(raw, "report_path"), "next": _str_field(raw, "next"), "llm": llm, "lines": _norm_str_list(raw, "lines"), "errors": _norm_dict_list(raw, "errors"), "blind_spots": _norm_str_list(raw, "blind_spots")}.
- 例子：normalize_result({"command": "status", "exit_code": 1}) -> {"command": "status", "target": "", "passed": True, "exit_code": 0, "owner": "", "headline": "", "report_path": "", "next": "", "llm": "zero-LLM", "lines": [], "errors": [], "blind_spots": []}; normalize_result({"command": "run", "passed": False, "llm": ""}) -> {"command": "run", "target": "", "passed": False, "exit_code": 1, "owner": "", "headline": "", "report_path": "", "next": "", "llm": "zero-LLM", "lines": [], "errors": [], "blind_spots": []}; normalize_result(None) -> {"command": "", "target": "", "passed": True, "exit_code": 0, "owner": "", "headline": "", "report_path": "", "next": "", "llm": "zero-LLM", "lines": [], "errors": [], "blind_spots": []}.

### _render_header
- 拿到：res: dict
- 交出：str
- 要做的事：if res["passed"] tag = "PASS" elif res["exit_code"] == 1 tag = "BLOCK" else tag = "ERROR"; header = f"[{tag}] {res['command']}"; if res["target"] header += f" {res['target']}"; header += f" [{res['llm']}]"; if res["owner"] header += f" (owner: {res['owner']})"; return header.
- 例子：_render_header({"passed": True, "exit_code": 0, "command": "run", "target": "u1", "llm": "zero-LLM", "owner": ""}) -> "[PASS] run u1 [zero-LLM]"; _render_header({"passed": False, "exit_code": 1, "command": "run", "target": "", "llm": "zero-LLM", "owner": "bob"}) -> "[BLOCK] run [zero-LLM] (owner: bob)"; _render_header({"passed": False, "exit_code": 2, "command": "run", "target": "", "llm": "zero-LLM", "owner": ""}) -> "[ERROR] run [zero-LLM]".

### _render_errors
- 拿到：errors: list[dict]
- 交出：list[str]
- 要做的事：out = []; for err in errors: line = f"  - [{err.get('code', 'ERR')}] {err.get('message', '')}"; if err.get("file") line += f" ({err['file']})"; out.append(line); return out.
- 例子：_render_errors([{"code": "E1", "message": "bad", "file": "a.py"}, {"message": "x"}]) -> ["  - [E1] bad (a.py)", "  - [ERR] x"]; _render_errors([]) -> [].

### _json_payload
- 拿到：res: dict
- 交出：dict
- 要做的事：return {"command": res["command"], "target": res["target"], "passed": res["passed"], "exit_code": res["exit_code"], "owner": res["owner"] or None, "llm": res["llm"], "headline": res["headline"], "errors": res["errors"], "blind_spots": res["blind_spots"], "report_path": res["report_path"] or None, "next": res["next"] or None}; the `errors` value is passed through verbatim as a list of dicts, where each error dict carries a `code` key, a `message` key, and an optional `file` key (e.g. {"code": "E1", "message": "bad", "file": "a.py"}); do not rename or drop the `message` key.
- 例子：_json_payload({"command": "run", "target": "", "passed": True, "exit_code": 0, "owner": "", "llm": "zero-LLM", "headline": "", "errors": [], "blind_spots": [], "report_path": "", "next": ""}) -> {"command": "run", "target": "", "passed": True, "exit_code": 0, "owner": None, "llm": "zero-LLM", "headline": "", "errors": [], "blind_spots": [], "report_path": None, "next": None}; _json_payload({"command": "run", "target": "u1", "passed": False, "exit_code": 1, "owner": "bob", "llm": "zero-LLM", "headline": "1 check failed", "errors": [{"code": "E1", "message": "bad", "file": "a.py"}], "blind_spots": ["x"], "report_path": "r.json", "next": "fix"}) -> {"command": "run", "target": "u1", "passed": False, "exit_code": 1, "owner": "bob", "llm": "zero-LLM", "headline": "1 check failed", "errors": [{"code": "E1", "message": "bad", "file": "a.py"}], "blind_spots": ["x"], "report_path": "r.json", "next": "fix"}.

### render_result
- 拿到：result: dict, as_json: bool
- 交出：str
- 要做的事：res = normalize_result(result); if as_json return json.dumps(_json_payload(res), indent=2, ensure_ascii=False); out = [_render_header(res)]; if res["headline"] out.append(f"  {res['headline']}"); out.extend(res["lines"]); out.extend(_render_errors(res["errors"])); if res["blind_spots"] out.append("  Not checked: " + "; ".join(res["blind_spots"])); if res["report_path"] out.append(f"  Report: {res['report_path']}"); if res["next"] out.append(f"Next: {res['next']}"); return "\n".join(out).
- 例子：render_result({"command": "run", "target": "u1", "passed": False, "exit_code": 1, "llm": "zero-LLM", "headline": "2 checks failed", "lines": ["  line1"], "errors": [{"code": "E1", "message": "bad", "file": "a.py"}], "blind_spots": ["x"], "report_path": "r.json", "next": "fix"}, False) -> "[BLOCK] run u1 [zero-LLM]\n  2 checks failed\n  line1\n  - [E1] bad (a.py)\n  Not checked: x\n  Report: r.json\nNext: fix"; render_result({"command": "status", "passed": True, "exit_code": 1}, True) -> "{\n  \"command\": \"status\",\n  \"target\": \"\",\n  \"passed\": true,\n  \"exit_code\": 0,\n  \"owner\": null,\n  \"llm\": \"zero-LLM\",\n  \"headline\": \"\",\n  \"errors\": [],\n  \"blind_spots\": [],\n  \"report_path\": null,\n  \"next\": null\n}".

## Requirement Coverage
- 1: parse_cli_argv, _parse_special, _parse_command_args
- 2: normalize_result, _str_field, _clamp_exit_code, _norm_str_list, _norm_dict_list
- 3: render_result, _render_header, _render_errors, _json_payload
