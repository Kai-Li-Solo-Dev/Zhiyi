# Unit Design: `cli_registry_core`

- **Unit**: `cli_registry_core` (Layer 1 — System Core, #9 in DAG)
- **Target Language**: Python 3.11+ (stdlib `copy`, `json`, `re`, `typing.Any` + `zhiyi.core.fact_envelope_core`, zero I/O)
- **Direct Dependency**:
  - `zhiyi.core.fact_envelope_core`: imports `require_non_empty_str`
- **Complexity Ceiling**: Every function MUST satisfy `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25`
- **Role**: KP2a Architect Function List Lock ("法", updated for KP2b Cold Auditor fixes)

---

## 1. Module Constants (Immutable)

| Constant | Type | Exact Value |
| --- | --- | --- |
| `EXIT_OK` | `int` | `0` |
| `EXIT_GATE_BLOCK` | `int` | `1` |
| `EXIT_USAGE_ERROR` | `int` | `2` |
| `EXIT_SYSTEM_ERROR` | `int` | `3` |
| `VALID_EXIT_CODES` | `frozenset[int]` | `frozenset({0, 1, 2, 3})` |
| `VALID_FLAG_TYPES` | `frozenset[str]` | `frozenset({"bool", "str", "list"})` |
| `VALID_OUTPUT_MODES` | `frozenset[str]` | `frozenset({"text", "json", "mcp"})` |
| `VALID_PRESETS` | `frozenset[str]` | `frozenset({"strict", "guided"})` |
| `_KEBAB_RE` | `re.Pattern[str]` | `re.compile(r"\A[a-z][a-z0-9-]*\Z", re.ASCII)` |
| `_DEFAULT_BY_TYPE` | `dict[str, Any]` | `{"bool": False, "str": None, "list": []}` |
| `_STATUS_EXIT_CODES` | `dict[str, int]` | `{"pass": 0, "ok": 0, "warn": 0, "block": 1, "fail": 1, "gate_block": 1, "usage_error": 2, "contract_error": 2, "invalid_args": 2, "system_error": 3, "env_error": 3, "sandbox_error": 3, "invariant_violation": 3}` |
| `_EXIT_CODE_STATUS` | `dict[int, str]` | `{0: "ok", 1: "gate_block", 2: "usage_error", 3: "system_error"}` |

### Built-in Command Definitions (`_BUILTIN_COMMANDS: list[dict[str, Any]]`)

| Command | `mcp_exposed` | Description | Flags (`name: type, default, choices, required, description`) | Positional (`name, required, choices, description`) |
| --- | --- | --- | --- | --- |
| `setup` | `False` | `"Bootstrap Zhiyi vNext workspace and verify toolchain."` | `force`: `bool`, `False`, `None`, `False`, `"Overwrite existing setup files."` | `[]` |
| `doctor` | `True` | `"Inspect environment, sandbox capability, and external tools."` | `strict`: `bool`, `False`, `None`, `False`, `"Fail on missing optional tools."` | `[]` |
| `init` | `False` | `"Initialize Zhiyi vNext project configuration."` | `preset`: `str`, `"guided"`, `["strict", "guided"]`, `False`, `"Default policy preset."`; `force`: `bool`, `False`, `None`, `False`, `"Overwrite existing configuration."` | `[]` |
| `check-prep` | `True` | `"Run KP1 preparation checks on spec and acceptance contract."` | `unit`: `str`, `None`, `None`, `False`, `"Target unit name."` | `[]` |
| `design` | `True` | `"Validate KP2a unit design and locked function list."` | `unit`: `str`, `None`, `None`, `True`, `"Target unit name."` | `[]` |
| `audit` | `True` | `"Run cold or overall auditor verification gate."` | `mode`: `str`, `"unit"`, `["unit", "map", "diff"]`, `False`, `"Audit scope mode."`; `unit`: `str`, `None`, `None`, `False`, `"Target unit name."` | `[]` |
| `build` | `True` | `"Run KP3 blind builder and write build manifest."` | `unit`: `str`, `None`, `None`, `True`, `"Target unit name."`; `dry-run`: `bool`, `False`, `None`, `False`, `"Validate inputs without writing files."` | `[]` |
| `verify` | `True` | `"Run KP4 and pre-PR verification gates."` | `preset`: `str`, `None`, `["strict", "guided"]`, `False`, `"Policy preset."`; `only`: `list`, `[]`, `["acceptance", "map", "link", "env", "review"]`, `False`, `"Run only selected gates."` | `[]` |
| `status` | `True` | `"Report unit lifecycle stages and drift signals."` | `unit`: `str`, `None`, `None`, `False`, `"Filter status to one unit."` | `[]` |
| `decide` | `True` | `"Record a human decision in the fingerprint ledger."` | `reason`: `str`, `None`, `None`, `False`, `"Decision rationale."` | `decision-id` (`required=True`, `choices=None`, `"Decision fingerprint identifier."`); `action` (`required=True`, `choices=["confirm", "reject", "waive"]`, `"Decision action."`) |

---

## 2. Locked Function List & Complexity Budget (27 Functions Total: 6 Public + 21 Private)

### 2.1 Public API (6 Functions)

| # | Signature | SPEC | Est. CC | Est. Nesting | Est. Lines |
| --- | --- | --- | --- | --- | --- |
| 1 | `get_builtin_registry() -> dict[str, dict[str, Any]]` | SPEC-CLI-01 | 1 | 0 | 2 |
| 2 | `validate_registry(commands: list[dict[str, Any]]) -> dict[str, dict[str, Any]]` | SPEC-CLI-02 | 5 | 2 | 12 |
| 3 | `export_mcp_tools(registry: dict[str, dict[str, Any]]) -> list[dict[str, Any]]` | SPEC-CLI-03 | 3 | 2 | 8 |
| 4 | `parse_argv(argv: list[str], registry: dict[str, dict[str, Any]] \| None = None) -> dict[str, Any]` | SPEC-CLI-04 | 5 | 1 | 15 |
| 5 | `resolve_exit_code(status: str, preset: str = "strict") -> int` | SPEC-CLI-05 | 3 | 1 | 8 |
| 6 | `format_command_output(command: str, payload: dict[str, Any], mode: str = "text", exit_code: int = 0) -> dict[str, Any]` | SPEC-CLI-06 | 4 | 1 | 18 |

### 2.2 Private Helper Functions (20 Functions)

| # | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
| --- | --- | --- | --- | --- | --- |
| 1 | `_require_bool(value: Any, field_name: str) -> bool` | Strictly check `type(value) is bool`; else raise `ValueError`. | 2 | 1 | 4 |
| 2 | `_require_kebab_name(value: Any, field_name: str) -> str` | Call `require_non_empty_str`, check `_KEBAB_RE.fullmatch`; else raise `ValueError`. | 2 | 1 | 5 |
| 3 | `_normalize_choices(raw: Any, field_name: str) -> list[str] \| None` | Return `None` if `raw is None`; else validate non-empty list of unique non-empty strings. | 6 | 2 | 13 |
| 4 | `_validate_list_default(default: Any, choices: list[str] \| None, name: str) -> list[str]` | Validate `default` is a `list` of `str` whose elements are in `choices` (when not `None`); return a fresh copy. | 5 | 2 | 10 |
| 5 | `_validate_flag_default(flag_type: str, default: Any, choices: list[str] \| None, name: str) -> Any` | Validate `default` against `flag_type` (`bool`/`str`) and `choices`; delegate `"list"` to `_validate_list_default`. | 5 | 2 | 12 |
| 6 | `_normalize_flag_spec(raw: Any) -> dict[str, Any]` | Validate one flag dict (reject reserved `"json"`, `bool` constraints, type, choices, default, description). | 6 | 2 | 19 |
| 7 | `_normalize_positionals(raw_pos: Any, flag_names: set[str]) -> list[dict[str, Any]]` | Validate positional list preserving input order, uniqueness against `flag_names` and prior positionals, and no required-after-optional order. | 6 | 2 | 18 |
| 8 | `_normalize_command_spec(raw: Any) -> dict[str, Any]` | Validate one command dict (`name`, `description`, `mcp_exposed`, `flags` list preserving input order + dup check, `positional`). | 6 | 2 | 18 |
| 9 | `_normalize_registry_map(registry: Any) -> dict[str, dict[str, Any]]` | Validate registry `dict` (non-empty, each key equals `value["name"]`) and delegate to `validate_registry`. | 6 | 2 | 10 |
| 10 | `_build_mcp_flag_property(flag: dict[str, Any]) -> dict[str, Any]` | Build JSON Schema property dict for a `bool`, `str`, or `list` flag. | 6 | 2 | 14 |
| 11 | `_build_mcp_tool(cmd: dict[str, Any]) -> dict[str, Any]` | Build one MCP tool object (`name`, `command`, `description`, `inputSchema` with sorted `properties` and `required`). | 6 | 2 | 19 |
| 12 | `_extract_command_token(argv: Any) -> tuple[str \| None, list[str], bool, str \| None]` | Validate `argv` is a `list` of `str`, scan leading `--json` flags, and return `(cmd_name, rest, json_mode, err)`. | 6 | 2 | 14 |
| 13 | `_consume_value_flag(flag: dict[str, Any], sep: str, eq_val: str, tokens: list[str], idx: int, parsed: dict[str, Any], provided: set[str]) -> tuple[int, str \| None]` | Extract value from `eq_val` or `tokens[idx + 1]`, reject missing/empty value, store into `parsed`, mark `provided`. | 6 | 1 | 16 |
| 14 | `_consume_flag_token(tokens: list[str], idx: int, flag_map: dict[str, dict[str, Any]], parsed: dict[str, Any], provided: set[str]) -> tuple[int, str \| None]` | Parse `--flag` / `--flag=val`; handle `--json=...`, unknown flag, `bool` flag, or delegate to `_consume_value_flag`. | 5 | 2 | 14 |
| 15 | `_scan_command_tokens(rest: list[str], flag_map: dict[str, dict[str, Any]], json_mode: bool) -> tuple[dict[str, Any], set[str], list[str], bool, str \| None]` | Scan tokens after command name, track `--json`, dispatch `--` flags to `_consume_flag_token`, reject unknown `-` flags, and collect positional values. | 6 | 2 | 20 |
| 16 | `_check_arg_choices(label: str, val: Any, choices: list[str] \| None, is_list: bool) -> str \| None` | Check scalar or list value against `choices`; return formatted error string or `None`. | 6 | 2 | 9 |
| 17 | `_bind_positionals(specs: list[dict[str, Any]], vals: list[str], parsed: dict[str, Any]) -> str \| None` | Bind positional tokens in order, checking unexpected extras, missing required args, and choices via `_check_arg_choices`. | 6 | 3 | 15 |
| 18 | `_validate_parsed_flags(specs: list[dict[str, Any]], parsed: dict[str, Any], provided: set[str]) -> str \| None` | Check missing required flags, fill omitted defaults (deep-copied), and validate flag choices via `_check_arg_choices`. | 5 | 2 | 12 |
| 19 | `_validate_output_inputs(command: str, payload: dict[str, Any], mode: str, exit_code: int) -> tuple[str, str]` | Validate `command`, `payload` (dict with all `str` keys), `mode` (`VALID_OUTPUT_MODES`), and strict `int` `exit_code` (`VALID_EXIT_CODES`); return `(clean_cmd, clean_mode)`. | 6 | 1 | 13 |
| 20 | `_format_text_body(clean_cmd: str, status: str, exit_code: int, payload: dict[str, Any]) -> str` | Format `text` mode output: `[STATUS] <cmd> (exit=<code>)` header plus sorted `key: value` lines. | 3 | 1 | 9 |

| 21 | `_finalize_command_parse(cmd_spec: dict[str, Any], parsed_args: dict[str, Any], json_mode: bool) -> dict[str, Any]` | Validate required flags/positionals and return canonical `parse_argv` success/error dict. | 5 | 2 | 16 |

> **Complexity Audit Note**: All 27 locked functions (6 public + 21 private) stay strictly within `CC <= 6`, `nesting <= 3`, and `non-empty lines <= 25`.

---

## 3. Detailed Function Contracts

### 3.1 `get_builtin_registry()`
- Returns `validate_registry(_BUILTIN_COMMANDS)` — a fresh deep-copied dict of the 10 built-in commands keyed by sorted command name (`audit`, `build`, `check-prep`, `decide`, `design`, `doctor`, `init`, `setup`, `status`, `verify`).

### 3.2 `validate_registry(commands)`
- **Validation**:
  - `commands` must be a non-empty `list` (else `ValueError("commands must be a non-empty list")`).
  - Each element must be a `dict` normalized as:
    - `name = _require_kebab_name(raw.get("name"), "command.name")`; duplicate `name` raises `ValueError(f"duplicate command: {name!r}")`.
    - `description = require_non_empty_str(raw.get("description"), "command.description")`.
    - `mcp_exposed = _require_bool(raw.get("mcp_exposed", False), "command.mcp_exposed")`.
    - `flags`: `raw.get("flags", [])` must be a `list` (preserving input order). Each flag dict:
      - `name = _require_kebab_name(flag.get("name"), "flag.name")`; `name == "json"` raises `ValueError("flag name 'json' is reserved")`; duplicate flag name raises `ValueError`.
      - `type`: `require_non_empty_str(flag.get("type"), "flag.type")`, must be in `VALID_FLAG_TYPES` (else `ValueError`).
      - `required = _require_bool(flag.get("required", False), "flag.required")`.
      - `choices = _normalize_choices(flag.get("choices"), "flag.choices")`.
      - If `type == "bool"` and (`required is True` or `choices is not None`): raise `ValueError`.
      - `default`: if `"default"` not in `flag`, uses `copy.deepcopy(_DEFAULT_BY_TYPE[type])`; else validated via `_validate_flag_default` (delegating `"list"` to `_validate_list_default`):
        - `"bool"`: strict `bool`.
        - `"str"`: `None` or `str` (if non-`None` and `choices` is not `None`, must be in `choices`).
        - `"list"`: `list` of `str` (if `choices` is not `None`, every item must be in `choices`); returned as a fresh `list(default)`.
      - `description = require_non_empty_str(flag.get("description"), "flag.description")`.
    - `positional`: `raw.get("positional", [])` must be a `list` (preserving input order). Each positional dict:
      - `name = _require_kebab_name(pos.get("name"), "positional.name")`; must not collide with any flag name or earlier positional name (else `ValueError`).
      - `required = _require_bool(pos.get("required", True), "positional.required")`; if `required is True` after any `required is False`, raise `ValueError`.
      - `choices = _normalize_choices(pos.get("choices"), "positional.choices")`.
      - `description = require_non_empty_str(pos.get("description"), "positional.description")`.
- **Return Schema**:
  `dict[str, dict[str, Any]]` with keys sorted alphabetically by command `name`.

### 3.3 `export_mcp_tools(registry)`
- **Validation**:
  - `registry` must be a non-empty `dict` where every key is a `str` equal to `value.get("name")` and all values pass `validate_registry` (else `ValueError`).
- **Behavior**:
  - Iterates over sorted command names where `cmd["mcp_exposed"] is True`.
  - Emits:
    ```python
    {
        "name": f"zhiyi_{cmd['name'].replace('-', '_')}",
        "command": cmd["name"],
        "description": cmd["description"],
        "inputSchema": {
            "type": "object",
            "properties": { ... },   # sorted by property name
            "required": [ ... ],     # sorted list of required positional & flag names
            "additionalProperties": False,
        },
    }
    ```
  - Property schemas:
    - Positional: `{"type": "string", "description": pos["description"]}` (+ `"enum": list(pos["choices"])` when `choices is not None`).
    - `bool` flag: `{"type": "boolean", "description": flag["description"], "default": flag["default"]}`.
    - `str` flag: `{"type": "string", "description": flag["description"]}` (+ `"default": flag["default"]` when `default is not None`, + `"enum": list(flag["choices"])` when `choices is not None`).
    - `list` flag: `{"type": "array", "items": {"type": "string"[, "enum": list(flag["choices"])]}, "description": flag["description"], "default": list(flag["default"])}`.

### 3.4 `parse_argv(argv, registry=None)`
- **API Input Validation (raises `ValueError`)**:
  - `argv` must be a `list` and every element must be a `str` (`isinstance(t, str)`).
  - `registry` must be `None` (uses `get_builtin_registry()`) or pass `_normalize_registry_map(registry)`.
- **Parsing Rules (usage errors return `ok=False, exit_code=2`)**:
  - `_extract_command_token(argv)` scans leading `--json` tokens before the command (`json_mode = True`); `--json=...` returns `error="--json does not take a value"`, `command=None`, `exit_code=2`.
  - First non-`--json` token is `cmd_name`. If none exists -> `error="missing command"`, `command=None`, `exit_code=2`.
  - If `cmd_name not in reg` -> `error=f"unknown command: {cmd_name}"`, `command=None`, `exit_code=2`.
  - `_scan_command_tokens(rest, flag_map, json_mode)` scans remaining tokens after `cmd_name`:
    - `"--json"` -> `json_mode = True`.
    - Starts with `"--"` -> delegates to `_consume_flag_token`:
      - `name, sep, eq_val = tok[2:].partition("=")`
      - If `name == "json"` -> `error="--json does not take a value"`.
      - If `name not in flag_map` -> `error=f"unknown flag: --{name}"`.
      - If `flag["type"] == "bool"`:
        - If `sep` -> `error=f"flag --{name} does not take a value"`.
        - Else sets `parsed[name] = True` and marks `name` provided.
      - If `flag["type"] in {"str", "list"}` -> delegates to `_consume_value_flag`:
        - If `sep`: `val = eq_val`.
        - Else: if no next token or next token starts with `"--"` -> `error=f"flag --{name} requires a value"`; else consumes `tokens[idx + 1]` as `val`.
        - If `val == ""` -> `error=f"flag --{name} requires a value"`.
        - For `"str"`: `parsed[name] = val` (last wins).
        - For `"list"`: appends `val` to `parsed[name]` (initialized to `[]` when first provided).
    - Starts with `"-"` (single dash, e.g. `"-x"`, `"-"`) -> `error=f"unknown flag: {tok}"`.
    - Otherwise -> appended to `pos_vals`.
  - Finalization in `parse_argv` chains `err = _bind_positionals(cmd["positional"], pos_vals, parsed) or _validate_parsed_flags(cmd["flags"], parsed, provided)`:
    1. `_bind_positionals`:
       - If `len(pos_vals) > len(cmd["positional"])` -> `error=f"unexpected positional argument: {pos_vals[len(cmd['positional'])]}"`.
       - For each positional spec `pos` at `idx`:
         - If `idx >= len(pos_vals)`:
           - If `pos["required"]` -> `error=f"missing required positional argument: {pos['name']}"`.
           - Else `parsed[pos["name"]] = None`.
         - Else checks `_check_arg_choices(pos["name"], val, pos["choices"], False)` -> `error=f"invalid value for {pos['name']}: {val!r} (expected one of {', '.join(pos['choices'])})"` or assigns `parsed[pos["name"]] = val`.
    2. `_validate_parsed_flags`:
       - For each flag spec `flag`:
         - If `flag["name"] not in provided`:
           - If `flag["required"]` -> `error=f"missing required flag: --{flag['name']}"`.
           - Else `parsed[flag["name"]] = copy.deepcopy(flag["default"])`.
         - Else checks `_check_arg_choices(f"--{name}", parsed[name], flag["choices"], flag["type"] == "list")` -> `error=f"invalid value for --{name}: {item!r} (expected one of {', '.join(choices)})"`.
- **Return Schema**:
  - Success: `{"ok": True, "command": cmd["name"], "args": parsed, "json_mode": json_mode, "exit_code": 0, "error": None}`
  - Usage error: `{"ok": False, "command": cmd_or_none, "args": {}, "json_mode": json_mode, "exit_code": 2, "error": error_str}`

### 3.5 `resolve_exit_code(status, preset="strict")`
- `clean_status = require_non_empty_str(status, "status").lower()`
- `clean_preset = require_non_empty_str(preset, "preset").lower()`
- If `clean_preset not in VALID_PRESETS`: raise `ValueError(f"invalid preset: {preset!r}")`.
- If `clean_status not in _STATUS_EXIT_CODES`: raise `ValueError(f"invalid status: {status!r}")`.
- Returns `_STATUS_EXIT_CODES[clean_status]` (`0`, `1`, `2`, or `3`).

### 3.6 `format_command_output(command, payload, mode="text", exit_code=0)`
- **Validation** (delegated to `_validate_output_inputs(command, payload, mode, exit_code)`):
  - `clean_cmd = require_non_empty_str(command, "command")`
  - `payload` must be a `dict` whose keys are all `str` (else `ValueError`).
  - `clean_mode = require_non_empty_str(mode, "mode").lower()`; must be in `VALID_OUTPUT_MODES` (else `ValueError`).
  - `type(exit_code) is int` and `exit_code in VALID_EXIT_CODES` (else `ValueError`; rejects `bool`).
- **Normalized Envelope**:
  ```python
  ok = exit_code == 0
  status = _EXIT_CODE_STATUS[exit_code]
  envelope = {
      "command": clean_cmd,
      "ok": ok,
      "status": status,
      "exit_code": exit_code,
      "payload": copy.deepcopy(payload),
  }
  ```
- **Mode Outputs**:
  - `"json"`:
    ```python
    {
        "mode": "json",
        "command": clean_cmd,
        "ok": ok,
        "status": status,
        "exit_code": exit_code,
        "content": json.dumps(envelope, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
    }
    ```
  - `"text"` (body delegated to `_format_text_body(clean_cmd, status, exit_code, envelope["payload"])`):
    - Header line: `f"[{status.upper()}] {clean_cmd} (exit={exit_code})"`
    - For each `key` in `sorted(payload.keys())`:
      - `val = payload[key]`
      - `rendered = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False, sort_keys=True)`
      - Line: `f"{key}: {rendered}"`
    - Joined by `"\n"`.
    - Returns `{"mode": "text", "command": clean_cmd, "ok": ok, "status": status, "exit_code": exit_code, "content": text}`.
  - `"mcp"`:
    ```python
    compact = json.dumps(envelope, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {
        "mode": "mcp",
        "command": clean_cmd,
        "ok": ok,
        "status": status,
        "exit_code": exit_code,
        "isError": not ok,
        "content": [{"type": "text", "text": compact}],
        "structuredContent": envelope,
    }
    ```

---

## 4. Python Defensive Checklist
1. **Strict Booleans & Integers**: `mcp_exposed`, `required`, and `bool` defaults use `type(v) is bool`; `exit_code` uses `type(v) is int` so `True`/`False` are rejected.
2. **Unhashable Safety**: Validate `isinstance(v, str)` (or `require_non_empty_str`) before any membership check against `VALID_*` or `_STATUS_EXIT_CODES` so `[]`/`{}` raise `ValueError`, never `TypeError`.
3. **Zero Side-Effects & Purity**: Never import `sys`, `os`, `argparse`, or I/O modules; never mutate caller-provided lists or dicts.
4. **Exact Deterministic Ordering**: Registry keys, MCP tool list, MCP `properties`/`required`, JSON keys, and `text` payload lines are all sorted deterministically; command `flags` and `positional` lists preserve input order.
