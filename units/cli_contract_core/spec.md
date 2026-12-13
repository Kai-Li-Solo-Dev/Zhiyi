# cli_contract_core Specification

## Goal
Pure, zero-I/O CLI argument parsing and unified `CommandResult` normalization/rendering for `zhiyi/cli/` (issues #124 and #26). Keeps every function simple (`C901 <= 6`, `nesting <= 3`, `<= 25 lines`) by decomposing into small helpers (target ~8–12 functions total).

## Requirements

1. **Parse CLI argv (`parse_cli_argv`)**:
   - Signature: `parse_cli_argv(argv: list[str], known_cmds: list[str], value_flags: dict[str, list[str]]) -> dict`.
   - `known_cmds`: list of valid command names (e.g. `["setup", "status", "run", "verify"]`).
   - `value_flags`: mapping from command name to list of flags taking a following string value (e.g. `{"run": ["--stop-after"], "setup": ["--preset", "--gate", "--lang"]}`).
   - Built-in boolean flags accepted by any command: `--json`, `--no-llm`, `--stamp`, `--gears`, `--dry-run`.
   - Special top-level forms:
     - Empty `argv`, or `argv[0]` in `{"-h", "--help"}`: return `{"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {"gears": "--gears" in argv}, "error": ""}`.
     - `argv[0] == "--gears"`: return `{"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {"gears": True}, "error": ""}`.
     - `argv[0]` in `{"-V", "--version"}`: return `{"ok": True, "exit_code": 0, "action": "version", "command": "", "positionals": [], "flags": {}, "error": ""}`.
     - `argv[0] == "help"`:
       - If `len(argv) == 1`: return help action with `command: ""`.
       - If `argv[1]` in `known_cmds`: return `{"ok": True, "exit_code": 0, "action": "help", "command": argv[1], "positionals": [], "flags": {}, "error": ""}`.
       - Else: return `{"ok": False, "exit_code": 2, "action": "error", "command": argv[1], "positionals": [], "flags": {}, "error": f"Unknown command: {argv[1]}"}`.
   - Normal command `cmd = argv[0]`:
     - If `cmd` not in `known_cmds`: return `ok: False, exit_code: 2, action: "error", command: cmd, positionals: [], flags: {}, error: f"Unknown command: {cmd}"`.
     - If `len(argv) >= 2` and `argv[1]` in `{"-h", "--help"}`: return `ok: True, exit_code: 0, action: "help", command: cmd, positionals: [], flags: {}, error: ""`.
     - Parse `argv[1:]` left to right:
       - Built-in boolean flag -> `flags[token.lstrip("-").replace("-", "_")] = True`.
       - In `value_flags.get(cmd, [])`: if no next token exists -> `ok: False, exit_code: 2, action: "error", command: cmd, positionals: [], flags: {}, error: f"Missing value for {token}"`; else set `flags[token.lstrip("-").replace("-", "_")] = next_token` and advance by 2.
       - Starts with `"--"` -> `ok: False, exit_code: 2, action: "error", command: cmd, positionals: [], flags: {}, error: f"Unknown flag: {token}"`.
       - Otherwise append to `positionals`.
     - Return `{"ok": True, "exit_code": 0, "action": "run", "command": cmd, "positionals": positionals, "flags": flags, "error": ""}`.

2. **Normalize `CommandResult` contract (`normalize_result`)**:
   - Signature: `normalize_result(raw: dict) -> dict`.
   - Normalize into a fixed-key dict:
     - `command`: `str(raw.get("command", ""))`
     - `target`: `str(raw.get("target", ""))`
     - `passed`: `bool(raw.get("passed", True))`
     - `exit_code`: integer clamped to `{0, 1, 2, 3}` (reject `bool`): if valid use it, else `0` if `passed` else `1`.
     - Read-only `status` rule: if `command == "status"` and `exit_code == 1`, force `exit_code = 0` and `passed = True`.
     - String fields defaulting to `""` when missing or `None`: `owner`, `headline`, `report_path`, `next`.
     - `llm`: string defaulting to `"zero-LLM"` when missing, `None`, or empty.
     - List fields: `lines` (list of strings), `errors` (list of dicts), `blind_spots` (list of strings).
   - Decompose helper functions (e.g. `_str_field`, `_clamp_exit_code`, `_norm_list`) so `normalize_result` stays at `C901 <= 6` (avoid chaining `or` inside dict literals!).

3. **Render `CommandResult` (`render_result`)**:
   - Signature: `render_result(result: dict, as_json: bool) -> str`.
   - First normalize `res = normalize_result(result)`.
   - If `as_json` is `True`: return `json.dumps` (`indent=2`, `ensure_ascii=False`) with keys `command`, `target`, `passed`, `exit_code`, `owner` (`None` if empty), `llm`, `headline`, `errors`, `blind_spots`, `report_path` (`None` if empty), `next` (`None` if empty).
   - If `as_json` is `False`:
     - Tag: `"PASS"` if `res["passed"]` else (`"BLOCK"` if `res["exit_code"] == 1` else `"ERROR"`).
     - Header: `f"[{tag}] {res['command']}"` + (`f" {res['target']}"` if `res["target"]` else `""`) + `f" [{res['llm']}]"` + (`f" (owner: {res['owner']})"` if `res["owner"]` else `""`).
     - Append `f"  {res['headline']}"` if `res["headline"]`.
     - Append each line in `res["lines"]`.
     - For each err in `res["errors"]`: append `f"  - [{err.get('code', 'ERR')}] {err.get('message', '')}"` + (`f" ({err['file']})"` if `err.get("file")` else `""`).
     - If `res["blind_spots"]`: append `"  Not checked: " + "; ".join(res["blind_spots"])`.
     - If `res["report_path"]`: append `f"  Report: {res['report_path']}"`.
     - If `res["next"]`: append `f"Next: {res['next']}"`.
     - Return `"\n".join(out)`.

## Scope & Boundaries
- Pure Python 3.11+ standard library only (`json`); zero disk I/O, zero subprocesses, zero external dependencies.
- Complexity limits: every function MUST stay at `C901 <= 6`, `nesting <= 3`, `<= 25 lines`.
- Every public function accepts and returns only JSON-serializable values.
