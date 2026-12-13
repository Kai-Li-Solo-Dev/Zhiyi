import json
import re


def _nonempty_lines(text):
    if not isinstance(text, str):
        return []
    return [line.strip() for line in text.splitlines() if line.strip()]


def is_audit_pass(text):
    if not isinstance(text, str):
        return False
    lines = _nonempty_lines(text)
    if not lines:
        return False
    first = lines[0]
    if first.startswith("[PASS]") or first.upper().startswith("VERDICT: PASS"):
        return True
    return any(re.fullmatch(r"VERDICT:\s*PASS", line, re.IGNORECASE) is not None for line in lines)


def _pick_raw(stdout, stderr):
    if isinstance(stdout, str) and stdout.strip():
        return stdout.strip()
    if isinstance(stderr, str):
        return stderr.strip()
    return ""


def _parse_json_obj(raw):
    if not raw.startswith("{"):
        return None
    try:
        decoded = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if isinstance(decoded, dict):
        return decoded
    return None


def _count_findings(obj):
    for key in ("errors", "issues", "findings"):
        value = obj.get(key)
        if isinstance(value, list):
            return len(value)
    return 0


def _first_line_if_text(value):
    if not isinstance(value, str):
        return None
    if value == "":
        return None
    return value.splitlines()[0]


def _summarize_json_obj(obj):
    summary = obj.get("summary")
    text = summary.get("text") if isinstance(summary, dict) else summary
    for c in (text, obj.get("headline")):
        line = _first_line_if_text(c)
        if line is not None:
            return line
    flag = obj.get("passed")
    if not isinstance(flag, bool):
        flag = obj.get("ok")
    if not isinstance(flag, bool):
        return None
    count = _count_findings(obj)
    verdict = {True: "PASS", False: "FAIL"}[flag]
    return f"{verdict} ({count} finding(s))"


def summarize_subcmd_output(stdout, stderr):
    raw = _pick_raw(stdout, stderr)
    if raw == "":
        return "(no output)"
    obj = _parse_json_obj(raw)
    line = None
    if obj is not None:
        line = _summarize_json_obj(obj)
    if line is not None:
        return line
    return raw.splitlines()[0]
