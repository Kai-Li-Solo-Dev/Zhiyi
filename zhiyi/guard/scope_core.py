import json
import re


def _normalize_scope_path(path):
    if not path:
        return ""
    s = path.strip()
    s = s.replace("\\", "/")
    s = re.sub(r"^(?:\./)+", "", s)
    return s.lstrip("/")


def _scope_glob_to_regex(pattern):
    tokens = re.findall(r"\*\*/|\*\*|\*|\?|.", pattern, re.DOTALL)
    mapping = {"**/": "(?:[^/]+/)*", "**": ".*", "*": "[^/]*", "?": "[^/]" }
    return "".join(mapping.get(t, re.escape(t)) for t in tokens)


def match_scope_pattern(path, pattern):
    p = _normalize_scope_path(path)
    pat = _normalize_scope_path(pattern)
    if not p or not pat:
        return False
    if pat.endswith("/"):
        pat = pat + "**"
    return re.fullmatch(_scope_glob_to_regex(pat), p) is not None


def check_paths(touched, allow, forbid):
    touched, allow, forbid = map(lambda x: x or [], (touched, allow, forbid))
    paths = sorted(set(filter(None, map(_normalize_scope_path, touched))))
    forbidden = list(filter(lambda p: any(map(lambda pat: match_scope_pattern(p, pat), forbid)), paths))
    clean_allow = list(filter(str.strip, allow))
    out = []
    if clean_allow:
        out = list(filter(lambda p: p not in forbidden and not any(map(lambda pat: match_scope_pattern(p, pat), clean_allow)), paths))
    return {"ok": not forbidden and not out, "forbidden": forbidden, "out_of_scope": out}


def parse_name_status_z(raw_text):
    tokens = list(filter(None, (raw_text or "").split("\0")))
    paths = []
    i = 0
    while i < len(tokens):
        status = tokens[i]
        step = 3 if status[0] in ("R", "C") else 2
        paths.extend(tokens[i+1:i+step])
        i += step
    return paths


def _safe_json_loads(line):
    try:
        value = json.loads(line)
    except (ValueError, TypeError):
        return None
    return value if isinstance(value, dict) else None


def extract_recent_alerts(jsonl_lines, limit):
    if limit <= 0:
        return []
    alerts = []
    for event in filter(None, map(_safe_json_loads, jsonl_lines or ())):
        if event.get("action") == "scope_set":
            alerts = []
        elif event.get("level") in ("FLAG", "BLOCK"):
            alerts.append(event)
    return alerts[-limit:]


def format_violation_msg(prefix, result):
    data = result or {}
    forbidden = data.get("forbidden") or []
    out_of_scope = data.get("out_of_scope") or []
    parts = []
    if forbidden:
        parts.append("forbidden: " + ", ".join(forbidden))
    if out_of_scope:
        parts.append("out-of-scope: " + ", ".join(out_of_scope))
    return f"{prefix} Scope boundary violated ({'; '.join(parts)})"
