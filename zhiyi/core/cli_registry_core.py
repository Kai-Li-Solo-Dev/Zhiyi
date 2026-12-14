"""Pure, deterministic CLI command registry and MCP/output primitives (Layer 1)."""

import copy
import json
import re
from typing import Any

from zhiyi.core import fact_envelope_core

EXIT_OK: int = 0
EXIT_GATE_BLOCK: int = 1
EXIT_USAGE_ERROR: int = 2
EXIT_SYSTEM_ERROR: int = 3

VALID_EXIT_CODES: frozenset[int] = frozenset({0, 1, 2, 3})
VALID_FLAG_TYPES: frozenset[str] = frozenset({"bool", "str", "list"})
VALID_OUTPUT_MODES: frozenset[str] = frozenset({"text", "json", "mcp"})
VALID_PRESETS: frozenset[str] = frozenset({"strict", "guided"})

_KEBAB_RE: re.Pattern[str] = re.compile(r"\A[a-z][a-z0-9-]*\Z", re.ASCII)
_DEFAULT_BY_TYPE: dict[str, Any] = {"bool": False, "str": None, "list": []}
_STATUS_EXIT_CODES: dict[str, int] = {
    "pass": 0,
    "ok": 0,
    "warn": 0,
    "block": 1,
    "fail": 1,
    "gate_block": 1,
    "usage_error": 2,
    "contract_error": 2,
    "invalid_args": 2,
    "system_error": 3,
    "env_error": 3,
    "sandbox_error": 3,
    "invariant_violation": 3,
}
_EXIT_CODE_STATUS: dict[int, str] = {
    0: "ok",
    1: "gate_block",
    2: "usage_error",
    3: "system_error",
}

_BUILTIN_COMMANDS: list[dict[str, Any]] = [
    {
        "name": "setup",
        "description": "Bootstrap Zhiyi vNext workspace and verify toolchain.",
        "mcp_exposed": False,
        "flags": [
            {
                "name": "force",
                "type": "bool",
                "default": False,
                "choices": None,
                "required": False,
                "description": "Overwrite existing setup files.",
            },
        ],
        "positional": [],
    },
    {
        "name": "doctor",
        "description": "Inspect environment, sandbox capability, and external tools.",
        "mcp_exposed": True,
        "flags": [
            {
                "name": "strict",
                "type": "bool",
                "default": False,
                "choices": None,
                "required": False,
                "description": "Fail on missing optional tools.",
            },
        ],
        "positional": [],
    },
    {
        "name": "init",
        "description": "Initialize Zhiyi vNext project configuration.",
        "mcp_exposed": False,
        "flags": [
            {
                "name": "preset",
                "type": "str",
                "default": "guided",
                "choices": ["strict", "guided"],
                "required": False,
                "description": "Default policy preset.",
            },
            {
                "name": "force",
                "type": "bool",
                "default": False,
                "choices": None,
                "required": False,
                "description": "Overwrite existing configuration.",
            },
        ],
        "positional": [],
    },
    {
        "name": "check-prep",
        "description": "Run KP1 preparation checks on spec and acceptance contract.",
        "mcp_exposed": True,
        "flags": [
            {
                "name": "unit",
                "type": "str",
                "default": None,
                "choices": None,
                "required": False,
                "description": "Target unit name.",
            },
        ],
        "positional": [],
    },
    {
        "name": "design",
        "description": "Validate KP2a unit design and locked function list.",
        "mcp_exposed": True,
        "flags": [
            {
                "name": "unit",
                "type": "str",
                "default": None,
                "choices": None,
                "required": True,
                "description": "Target unit name.",
            },
        ],
        "positional": [],
    },
    {
        "name": "audit",
        "description": "Run cold or overall auditor verification gate.",
        "mcp_exposed": True,
        "flags": [
            {
                "name": "mode",
                "type": "str",
                "default": "unit",
                "choices": ["unit", "map", "diff"],
                "required": False,
                "description": "Audit scope mode.",
            },
            {
                "name": "unit",
                "type": "str",
                "default": None,
                "choices": None,
                "required": False,
                "description": "Target unit name.",
            },
        ],
        "positional": [],
    },
    {
        "name": "build",
        "description": "Run KP3 blind builder and write build manifest.",
        "mcp_exposed": True,
        "flags": [
            {
                "name": "unit",
                "type": "str",
                "default": None,
                "choices": None,
                "required": True,
                "description": "Target unit name.",
            },
            {
                "name": "dry-run",
                "type": "bool",
                "default": False,
                "choices": None,
                "required": False,
                "description": "Validate inputs without writing files.",
            },
        ],
        "positional": [],
    },
    {
        "name": "verify",
        "description": "Run KP4 and pre-PR verification gates.",
        "mcp_exposed": True,
        "flags": [
            {
                "name": "preset",
                "type": "str",
                "default": None,
                "choices": ["strict", "guided"],
                "required": False,
                "description": "Policy preset.",
            },
            {
                "name": "only",
                "type": "list",
                "default": [],
                "choices": ["acceptance", "map", "link", "env", "review"],
                "required": False,
                "description": "Run only selected gates.",
            },
        ],
        "positional": [],
    },
    {
        "name": "status",
        "description": "Report unit lifecycle stages and drift signals.",
        "mcp_exposed": True,
        "flags": [
            {
                "name": "unit",
                "type": "str",
                "default": None,
                "choices": None,
                "required": False,
                "description": "Filter status to one unit.",
            },
        ],
        "positional": [],
    },
    {
        "name": "decide",
        "description": "Record a human decision in the fingerprint ledger.",
        "mcp_exposed": True,
        "flags": [
            {
                "name": "reason",
                "type": "str",
                "default": None,
                "choices": None,
                "required": False,
                "description": "Decision rationale.",
            },
        ],
        "positional": [
            {
                "name": "decision-id",
                "required": True,
                "choices": None,
                "description": "Decision fingerprint identifier.",
            },
            {
                "name": "action",
                "required": True,
                "choices": ["confirm", "reject", "waive"],
                "description": "Decision action.",
            },
        ],
    },
]


def _require_bool(value: Any, field_name: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{field_name} must be a bool")
    return value


def _require_kebab_name(value: Any, field_name: str) -> str:
    clean = fact_envelope_core.require_non_empty_str(value, field_name)
    if _KEBAB_RE.fullmatch(clean) is None:
        raise ValueError(f"invalid {field_name}: {value!r}")
    return clean


def _normalize_choices(raw: Any, field_name: str) -> list[str] | None:
    if raw is None:
        return None
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{field_name} must be a non-empty list")
    result: list[str] = []
    seen: set[str] = set()
    for item in raw:
        clean = fact_envelope_core.require_non_empty_str(item, field_name)
        if clean in seen:
            raise ValueError(f"duplicate choice in {field_name}: {clean!r}")
        seen.add(clean)
        result.append(clean)
    return result


def _validate_list_default(
    default: Any, choices: list[str] | None, name: str
) -> list[str]:
    if not isinstance(default, list):
        raise ValueError(f"default for {name!r} must be a list")
    result: list[str] = []
    for item in default:
        if not isinstance(item, str):
            raise ValueError(f"default item for {name!r} must be a str")
        if choices is not None and item not in choices:
            raise ValueError(f"default item {item!r} for {name!r} not in choices")
        result.append(item)
    return result


def _validate_flag_default(
    flag_type: str, default: Any, choices: list[str] | None, name: str
) -> Any:
    if flag_type == "bool":
        return _require_bool(default, f"default for {name!r}")
    if flag_type == "list":
        return _validate_list_default(default, choices, name)
    if default is None:
        return None
    if not isinstance(default, str):
        raise ValueError(f"default for {name!r} must be a str or None")
    err = _check_arg_choices(name, default, choices, False)
    if err is not None:
        raise ValueError(err)
    return default


def _normalize_flag_spec(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("flag must be a dict")
    name = _require_kebab_name(raw.get("name"), "flag.name")
    if name == "json":
        raise ValueError("flag name 'json' is reserved")
    flag_type = fact_envelope_core.require_non_empty_str(raw.get("type"), "flag.type")
    if flag_type not in VALID_FLAG_TYPES:
        raise ValueError(f"invalid flag.type: {flag_type!r}")
    required = _require_bool(raw.get("required", False), "flag.required")
    choices = _normalize_choices(raw.get("choices"), "flag.choices")
    if flag_type == "bool" and any((required, choices is not None)):
        raise ValueError("bool flag cannot be required or have choices")
    raw_default = raw.get("default", _DEFAULT_BY_TYPE[flag_type])
    default = _validate_flag_default(flag_type, raw_default, choices, name)
    desc = fact_envelope_core.require_non_empty_str(raw.get("description"), "flag.description")
    return {
        "name": name, "type": flag_type, "default": default,
        "choices": choices, "required": required, "description": desc,
    }


def _normalize_positionals(raw_pos: Any, flag_names: set[str]) -> list[dict[str, Any]]:
    if not isinstance(raw_pos, list):
        raise ValueError("positional must be a list")
    seen = set(flag_names)
    saw_optional = False
    result: list[dict[str, Any]] = []
    for pos in raw_pos:
        if not isinstance(pos, dict):
            raise ValueError("positional entry must be a dict")
        name = _require_kebab_name(pos.get("name"), "positional.name")
        if name in seen:
            raise ValueError(f"duplicate argument name: {name!r}")
        seen.add(name)
        required = _require_bool(pos.get("required", True), "positional.required")
        if (required, saw_optional) == (True, True):
            raise ValueError(f"required positional {name!r} after optional positional")
        saw_optional = saw_optional | (not required)
        choices = _normalize_choices(pos.get("choices"), "positional.choices")
        desc = fact_envelope_core.require_non_empty_str(pos.get("description"), "positional.description")
        result.append({"name": name, "required": required, "choices": choices, "description": desc})
    return result


def _normalize_command_spec(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("command must be a dict")
    name = _require_kebab_name(raw.get("name"), "command.name")
    desc = fact_envelope_core.require_non_empty_str(raw.get("description"), "command.description")
    mcp_exposed = _require_bool(raw.get("mcp_exposed", False), "command.mcp_exposed")
    raw_flags = raw.get("flags", [])
    if not isinstance(raw_flags, list):
        raise ValueError("flags must be a list")
    flags: list[dict[str, Any]] = []
    flag_names: set[str] = set()
    for item in raw_flags:
        flag = _normalize_flag_spec(item)
        if flag["name"] in flag_names:
            raise ValueError(f"duplicate flag: {flag['name']!r}")
        flag_names.add(flag["name"])
        flags.append(flag)
    positional = _normalize_positionals(raw.get("positional", []), flag_names)
    return {
        "name": name, "description": desc, "mcp_exposed": mcp_exposed,
        "flags": flags, "positional": positional,
    }


def _normalize_registry_map(registry: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(registry, dict) or not registry:
        raise ValueError("registry must be a non-empty dict")
    commands: list[dict[str, Any]] = []
    for key, val in registry.items():
        if not isinstance(val, dict) or val.get("name") != key:
            raise ValueError(f"registry key {key!r} does not match command dict")
        commands.append(val)
    return validate_registry(commands)


def _build_mcp_flag_property(flag: dict[str, Any]) -> dict[str, Any]:
    if flag["type"] == "bool":
        return {"type": "boolean", "description": flag["description"], "default": flag["default"]}
    if flag["type"] == "list":
        items: dict[str, Any] = {"type": "string"}
        if flag["choices"] is not None:
            items["enum"] = list(flag["choices"])
        return {
            "type": "array", "items": items,
            "description": flag["description"], "default": list(flag["default"]),
        }
    prop: dict[str, Any] = {"type": "string", "description": flag["description"]}
    if flag["default"] is not None:
        prop["default"] = flag["default"]
    if flag["choices"] is not None:
        prop["enum"] = list(flag["choices"])
    return prop


def _build_mcp_tool(cmd: dict[str, Any]) -> dict[str, Any]:
    raw_props: dict[str, dict[str, Any]] = {}
    required: list[str] = []
    for pos in cmd["positional"]:
        prop: dict[str, Any] = {"type": "string", "description": pos["description"]}
        if pos["choices"] is not None:
            prop["enum"] = list(pos["choices"])
        raw_props[pos["name"]] = prop
        if pos["required"]:
            required.append(pos["name"])
    for flag in cmd["flags"]:
        raw_props[flag["name"]] = _build_mcp_flag_property(flag)
        if flag["required"]:
            required.append(flag["name"])
    return {
        "name": f"zhiyi_{cmd['name'].replace('-', '_')}",
        "command": cmd["name"],
        "description": cmd["description"],
        "inputSchema": {
            "type": "object",
            "properties": dict(sorted(raw_props.items())),
            "required": sorted(required),
            "additionalProperties": False,
        },
    }


def _extract_command_token(
    argv: Any,
) -> tuple[str | None, list[str], bool, str | None]:
    if not isinstance(argv, list):
        raise ValueError("argv must be a list of strings")
    if not all(map(str.__instancecheck__, argv)):
        raise ValueError("argv must be a list of strings")
    json_mode = False
    for idx, tok in enumerate(argv):
        if tok == "--json":
            json_mode = True
        elif tok.startswith("--json="):
            return (None, [], json_mode, "--json does not take a value")
        else:
            return (tok, argv[idx + 1 :], json_mode, None)
    return (None, [], json_mode, "missing command")


def _consume_value_flag(
    flag: dict[str, Any], sep: str, eq_val: str,
    tokens: list[str], idx: int, parsed: dict[str, Any], provided: set[str],
) -> tuple[int, str | None]:
    name = flag["name"]
    if sep:
        val, next_idx = eq_val, idx + 1
    elif idx + 1 >= len(tokens) or tokens[idx + 1].startswith("--"):
        return (idx + 1, f"flag --{name} requires a value")
    else:
        val, next_idx = tokens[idx + 1], idx + 2
    if val == "":
        return (next_idx, f"flag --{name} requires a value")
    if flag["type"] == "list":
        parsed.setdefault(name, []).append(val)
    else:
        parsed[name] = val
    provided.add(name)
    return (next_idx, None)


def _consume_flag_token(
    tokens: list[str], idx: int, flag_map: dict[str, dict[str, Any]],
    parsed: dict[str, Any], provided: set[str],
) -> tuple[int, str | None]:
    name, sep, eq_val = tokens[idx][2:].partition("=")
    if name == "json":
        return (idx + 1, "--json does not take a value")
    if name not in flag_map:
        return (idx + 1, f"unknown flag: --{name}")
    flag = flag_map[name]
    if flag["type"] == "bool":
        if sep:
            return (idx + 1, f"flag --{name} does not take a value")
        parsed[name] = True
        provided.add(name)
        return (idx + 1, None)
    return _consume_value_flag(flag, sep, eq_val, tokens, idx, parsed, provided)


def _scan_command_tokens(
    rest: list[str], flag_map: dict[str, dict[str, Any]], json_mode: bool
) -> tuple[dict[str, Any], set[str], list[str], bool, str | None]:
    parsed: dict[str, Any] = {}
    provided: set[str] = set()
    pos_vals: list[str] = []
    idx = 0
    while idx < len(rest):
        tok = rest[idx]
        if tok == "--json":
            json_mode, idx = True, idx + 1
        elif tok.startswith("--"):
            idx, err = _consume_flag_token(rest, idx, flag_map, parsed, provided)
            if err is not None:
                return (parsed, provided, pos_vals, json_mode, err)
        elif tok.startswith("-"):
            return (parsed, provided, pos_vals, json_mode, f"unknown flag: {tok}")
        else:
            pos_vals.append(tok)
            idx += 1
    return (parsed, provided, pos_vals, json_mode, None)


def _check_arg_choices(
    label: str, val: Any, choices: list[str] | None, is_list: bool
) -> str | None:
    if choices is None:
        return None
    items = val if is_list else [val]
    for item in items:
        if item not in choices:
            return f"invalid value for {label}: {item!r} (expected one of {', '.join(choices)})"
    return None


def _bind_positionals(
    specs: list[dict[str, Any]], vals: list[str], parsed: dict[str, Any]
) -> str | None:
    if len(vals) > len(specs):
        return f"unexpected positional argument: {vals[len(specs)]}"
    for idx, pos in enumerate(specs):
        if idx >= len(vals):
            if pos["required"]:
                return f"missing required positional argument: {pos['name']}"
            parsed[pos["name"]] = None
        else:
            err = _check_arg_choices(pos["name"], vals[idx], pos["choices"], False)
            if err is not None:
                return err
            parsed[pos["name"]] = vals[idx]
    return None


def _validate_parsed_flags(
    specs: list[dict[str, Any]], parsed: dict[str, Any], provided: set[str]
) -> str | None:
    for flag in specs:
        name = flag["name"]
        if name not in provided:
            if flag["required"]:
                return f"missing required flag: --{name}"
            parsed[name] = copy.deepcopy(flag["default"])
        else:
            err = _check_arg_choices(
                f"--{name}", parsed[name], flag["choices"], flag["type"] == "list"
            )
            if err is not None:
                return err
    return None


def _validate_output_inputs(
    command: str, payload: dict[str, Any], mode: str, exit_code: int
) -> tuple[str, str]:
    clean_cmd = fact_envelope_core.require_non_empty_str(command, "command")
    if not isinstance(payload, dict) or not all(map(str.__instancecheck__, payload)):
        raise ValueError("payload must be a dict with string keys")
    clean_mode = fact_envelope_core.require_non_empty_str(mode, "mode").lower()
    if clean_mode not in VALID_OUTPUT_MODES:
        raise ValueError(f"invalid mode: {mode!r}")
    if type(exit_code) is not int or exit_code not in VALID_EXIT_CODES:
        raise ValueError(f"invalid exit_code: {exit_code!r}")
    return (clean_cmd, clean_mode)


def _format_text_body(
    clean_cmd: str, status: str, exit_code: int, payload: dict[str, Any]
) -> str:
    lines = [f"[{status.upper()}] {clean_cmd} (exit={exit_code})"]
    for key in sorted(payload.keys()):
        val = payload[key]
        rendered = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False, sort_keys=True)
        lines.append(f"{key}: {rendered}")
    return "\n".join(lines)


def get_builtin_registry() -> dict[str, dict[str, Any]]:
    return validate_registry(_BUILTIN_COMMANDS)


def validate_registry(commands: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(commands, list) or not commands:
        raise ValueError("commands must be a non-empty list")
    indexed: dict[str, dict[str, Any]] = {}
    for raw in commands:
        spec = _normalize_command_spec(raw)
        name = spec["name"]
        if name in indexed:
            raise ValueError(f"duplicate command: {name!r}")
        indexed[name] = spec
    return dict(sorted(indexed.items()))


def export_mcp_tools(registry: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    reg = _normalize_registry_map(registry)
    return [_build_mcp_tool(reg[name]) for name in sorted(reg) if reg[name]["mcp_exposed"]]


def _finalize_command_parse(
    cmd: dict[str, Any], rest: list[str], json_mode: bool
) -> dict[str, Any]:
    flag_map = dict(map(lambda f: (f["name"], f), cmd["flags"]))
    parsed, provided, pos_vals, json_mode, err = _scan_command_tokens(rest, flag_map, json_mode)
    err = err or _bind_positionals(cmd["positional"], pos_vals, parsed) or _validate_parsed_flags(cmd["flags"], parsed, provided)
    if err is not None:
        return {"ok": False, "command": cmd["name"], "args": {}, "json_mode": json_mode, "exit_code": EXIT_USAGE_ERROR, "error": err}
    return {"ok": True, "command": cmd["name"], "args": parsed, "json_mode": json_mode, "exit_code": EXIT_OK, "error": None}


def parse_argv(
    argv: list[str], registry: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any]:
    reg = get_builtin_registry() if registry is None else _normalize_registry_map(registry)
    cmd_name, rest, json_mode, err = _extract_command_token(argv)
    if err is not None:
        return {"ok": False, "command": None, "args": {}, "json_mode": json_mode, "exit_code": EXIT_USAGE_ERROR, "error": err}
    if cmd_name not in reg:
        return {"ok": False, "command": None, "args": {}, "json_mode": json_mode, "exit_code": EXIT_USAGE_ERROR, "error": f"unknown command: {cmd_name}"}
    return _finalize_command_parse(reg[cmd_name], rest, json_mode)


def resolve_exit_code(status: str, preset: str = "strict") -> int:
    clean_status = fact_envelope_core.require_non_empty_str(status, "status").lower()
    clean_preset = fact_envelope_core.require_non_empty_str(preset, "preset").lower()
    if clean_preset not in VALID_PRESETS:
        raise ValueError(f"invalid preset: {preset!r}")
    if clean_status not in _STATUS_EXIT_CODES:
        raise ValueError(f"invalid status: {status!r}")
    return _STATUS_EXIT_CODES[clean_status]


def format_command_output(
    command: str, payload: dict[str, Any], mode: str = "text", exit_code: int = 0
) -> dict[str, Any]:
    clean_cmd, clean_mode = _validate_output_inputs(command, payload, mode, exit_code)
    ok = exit_code == EXIT_OK
    status = _EXIT_CODE_STATUS[exit_code]
    envelope = {
        "command": clean_cmd,
        "ok": ok,
        "status": status,
        "exit_code": exit_code,
        "payload": copy.deepcopy(payload),
    }
    base = {"mode": clean_mode, "command": clean_cmd, "ok": ok, "status": status, "exit_code": exit_code}
    if clean_mode == "text":
        return {**base, "content": _format_text_body(clean_cmd, status, exit_code, envelope["payload"])}
    compact = json.dumps(envelope, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if clean_mode == "json":
        return {**base, "content": compact}
    return {**base, "isError": not ok, "content": [{"type": "text", "text": compact}], "structuredContent": envelope}
