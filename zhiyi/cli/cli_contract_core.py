import json


def _parse_special(argv, known_cmds):
    first = (argv + [""])[0]
    base = {"ok": True, "exit_code": 0, "action": "help", "command": "", "positionals": [], "flags": {}, "error": ""}
    if first in ("", "-h", "--help", "--gears"):
        base["flags"] = {"gears": "--gears" in argv}
        return base
    if first in ("-V", "--version"):
        base["action"] = "version"
        return base
    if first != "help":
        return None
    if len(argv) == 1:
        return base
    target = argv[1]
    if target in known_cmds:
        base["command"] = target
        return base
    base.update({"ok": False, "exit_code": 2, "action": "error", "command": target, "error": f"Unknown command: {target}"})
    return base


def _parse_command_args(cmd, tokens, value_flags):
    builtin = ("--json", "--no-llm", "--stamp", "--gears", "--dry-run")
    vflags = value_flags.get(cmd, [])
    positionals = []
    flags = {}
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token in builtin:
            flags[token.lstrip("-").replace("-", "_")] = True
            i += 1
        elif token in vflags:
            if i + 1 >= len(tokens):
                return {"ok": False, "positionals": [], "flags": {}, "error": f"Missing value for {token}"}
            flags[token.lstrip("-").replace("-", "_")] = tokens[i + 1]
            i += 2
        elif token.startswith("--"):
            return {"ok": False, "positionals": [], "flags": {}, "error": f"Unknown flag: {token}"}
        else:
            positionals.append(token)
            i += 1
    return {"ok": True, "positionals": positionals, "flags": flags, "error": ""}


def parse_cli_argv(argv, known_cmds, value_flags):
    special = _parse_special(argv, known_cmds)
    if special is not None:
        return special
    cmd = argv[0]
    if cmd not in known_cmds:
        return {"ok": False, "exit_code": 2, "action": "error", "command": cmd, "positionals": [], "flags": {}, "error": f"Unknown command: {cmd}"}
    if len(argv) >= 2 and argv[1] in ("-h", "--help"):
        return {"ok": True, "exit_code": 0, "action": "help", "command": cmd, "positionals": [], "flags": {}, "error": ""}
    parsed = _parse_command_args(cmd, argv[1:], value_flags)
    if parsed["ok"] is False:
        return {"ok": False, "exit_code": 2, "action": "error", "command": cmd, "positionals": [], "flags": {}, "error": parsed["error"]}
    return {"ok": True, "exit_code": 0, "action": "run", "command": cmd, "positionals": parsed["positionals"], "flags": parsed["flags"], "error": ""}


def _str_field(raw, key, default):
    val = raw.get(key, default)
    if val is None:
        return default
    return str(val)


def _clamp_exit_code(raw, passed):
    val = raw.get("exit_code")
    if isinstance(val, bool) or not isinstance(val, int):
        return 0 if passed else 1
    if val in (0, 1, 2, 3):
        return val
    return 0 if passed else 1


def _norm_str_list(raw, key):
    val = raw.get(key)
    if not isinstance(val, list):
        return []
    return [str(x) for x in val]


def _norm_dict_list(raw, key):
    val = raw.get(key)
    if not isinstance(val, list):
        return []
    return [x for x in val if isinstance(x, dict)]


def normalize_result(raw):
    if not isinstance(raw, dict):
        raw = {}
    passed = bool(raw.get("passed", True))
    exit_code = _clamp_exit_code(raw, passed)
    command = _str_field(raw, "command", "")
    if command == "status" and exit_code == 1:
        exit_code = 0
        passed = True
    llm = _str_field(raw, "llm", "zero-LLM") or "zero-LLM"
    return {
        "command": command,
        "target": _str_field(raw, "target", ""),
        "passed": passed,
        "exit_code": exit_code,
        "owner": _str_field(raw, "owner", ""),
        "headline": _str_field(raw, "headline", ""),
        "report_path": _str_field(raw, "report_path", ""),
        "next": _str_field(raw, "next", ""),
        "llm": llm,
        "lines": _norm_str_list(raw, "lines"),
        "errors": _norm_dict_list(raw, "errors"),
        "blind_spots": _norm_str_list(raw, "blind_spots"),
    }


def _render_header(res):
    if res["passed"]:
        tag = "PASS"
    elif res["exit_code"] == 1:
        tag = "BLOCK"
    else:
        tag = "ERROR"
    header = f"[{tag}] {res['command']}"
    if res["target"]:
        header += f" {res['target']}"
    header += f" [{res['llm']}]"
    if res["owner"]:
        header += f" (owner: {res['owner']})"
    return header


def _render_errors(errors):
    out = []
    for err in errors:
        line = f"  - [{err.get('code', 'ERR')}] {err.get('message', '')}"
        if err.get("file"):
            line += f" ({err['file']})"
        out.append(line)
    return out


def _json_payload(res):
    return {
        "command": res["command"],
        "target": res["target"],
        "passed": res["passed"],
        "exit_code": res["exit_code"],
        "owner": res["owner"] or None,
        "llm": res["llm"],
        "headline": res["headline"],
        "errors": res["errors"],
        "blind_spots": res["blind_spots"],
        "report_path": res["report_path"] or None,
        "next": res["next"] or None,
    }


def render_result(result, as_json):
    res = normalize_result(result)
    if as_json:
        return json.dumps(_json_payload(res), indent=2, ensure_ascii=False)
    out = [_render_header(res)]
    if res["headline"]:
        out.append(f"  {res['headline']}")
    out.extend(res["lines"])
    out.extend(_render_errors(res["errors"]))
    if res["blind_spots"]:
        out.append("  Not checked: " + "; ".join(res["blind_spots"]))
    if res["report_path"]:
        out.append(f"  Report: {res['report_path']}")
    if res["next"]:
        out.append(f"Next: {res['next']}")
    return "\n".join(out)
