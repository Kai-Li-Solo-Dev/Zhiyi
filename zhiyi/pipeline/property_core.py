"""Property cases: rules and language-agnostic evaluation (no I/O).

A case may set `預期` to {"性質": [[path, op, operand], ...]} instead of an exact value. Each check
must hold on the function's result. This exists for functions whose exact result cannot be worked
out by hand (floating point, trigonometry, PRNG), so the Architect writes conditions, not numbers.

- path: "" (the whole result) or dot-separated segments: a key, an index, or `*` (every element).
- op: == != < <= > >= len
- operand: a JSON value, or {"參數": path} to refer to a single value in the arguments
  (its first segment is the argument index; `*` is not allowed in an argument path).

Strict on purpose: a missing path fails, `*` over an empty list fails, `<`-style ops need finite
numbers on both sides, and results containing NaN/Infinity fail. No arithmetic, no custom code,
no and/or: when a check needs more, use an exact value.
"""
from __future__ import annotations

import json
import math
import re

KEY = "性質"
ARG_KEY = "參數"
OPS = ("==", "!=", "<", "<=", ">", ">=", "len")
ORDER_OPS = ("<", "<=", ">", ">=")
SEGMENT_RE = re.compile(r"^(\*|\d+|[A-Za-z_][A-Za-z0-9_]*)$")
SUPPORTED_LANGS = ("typescript",)


def is_property_case(case: dict) -> bool:
    want = case.get("預期")
    return isinstance(want, dict) and KEY in want


def is_arg_ref(operand: object) -> bool:
    return isinstance(operand, dict) and ARG_KEY in operand


def path_ok(path: object) -> bool:
    if not isinstance(path, str):
        return False
    return path == "" or all(SEGMENT_RE.match(seg) for seg in path.split("."))


def arg_path_ok(path: object) -> bool:
    if not isinstance(path, str) or not path:
        return False
    segs = path.split(".")
    return segs[0].isdigit() and "*" not in segs and all(SEGMENT_RE.match(seg) for seg in segs)


def _is_finite_number(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _operand_problem(op: str, operand: object) -> str:
    if is_arg_ref(operand):
        ref = operand.get(ARG_KEY)
        if set(operand) != {ARG_KEY} or not arg_path_ok(ref):
            return 'an argument reference must be {"參數": "<index>[.path]"} (no `*`)'
        return ""
    if op == "len" and not (isinstance(operand, int) and not isinstance(operand, bool) and operand >= 0):
        return "len needs a non-negative integer"
    if op in ORDER_OPS and not _is_finite_number(operand):
        return f"{op} needs a number"
    return ""


def check_problem(check: object) -> str:
    """Why one [path, op, operand] check is malformed, or "" when it is fine."""
    if not isinstance(check, list) or len(check) != 3:
        return "each check must be [path, op, operand]"
    path, op, operand = check
    if not path_ok(path):
        return f"bad path {path!r}"
    if op not in OPS:
        return f"unknown op {op!r} (use one of {' '.join(OPS)})"
    return _operand_problem(op, operand)


def case_problems(fn_name: str, idx: int, case: dict, lang: str) -> list[str]:
    """Problems with one property case (empty when it is fine or not a property case)."""
    if not is_property_case(case):
        return []
    where = f"cases_{fn_name}.json case {idx}"
    if lang not in SUPPORTED_LANGS:
        return [f"{where}: property checks (性質) are supported only for {', '.join(SUPPORTED_LANGS)}, not {lang}"]
    want = case["預期"]
    checks = want[KEY]
    if set(want) != {KEY} or not isinstance(checks, list) or not checks:
        return [f"{where}: 預期 must be exactly {{\"性質\": [<at least one check>]}}"]
    return [f"{where} check {n}: {p}" for n, p in enumerate((check_problem(c) for c in checks), 1) if p]


def cases_problems(fn_name: str, cases: list, lang: str) -> list[str]:
    out: list[str] = []
    for idx, case in enumerate(cases, 1):
        if isinstance(case, dict):
            out += case_problems(fn_name, idx, case, lang)
    return out


def referenced_keys(checks: object) -> list[str]:
    """Object field names referenced in property check paths (for spec key coverage)."""
    if not isinstance(checks, list):
        return []
    keys: list[str] = []
    for check in checks:
        if not isinstance(check, list) or not check or not isinstance(check[0], str):
            continue
        for seg in check[0].split("."):
            if seg and seg != "*" and not seg.isdigit():
                keys.append(seg)
    return list(dict.fromkeys(keys))


def _step_value(cur: object, seg: str) -> tuple[bool, list]:
    if seg == "*":
        if not isinstance(cur, list) or not cur:
            return False, []
        return True, list(cur)
    if isinstance(cur, list):
        if not seg.isdigit():
            return False, []
        idx = int(seg)
        return (True, [cur[idx]]) if idx < len(cur) else (False, [])
    if isinstance(cur, dict) and seg in cur:
        return True, [cur[seg]]
    return False, []


def at_path(value: object, path: str) -> list | None:
    """Resolve dot-separated path (with `*` fan-out). Returns None if any step fails."""
    vals: list = [value]
    for seg in [] if path == "" else path.split("."):
        nxt: list = []
        for cur in vals:
            ok, found = _step_value(cur, seg)
            if not ok:
                return None
            nxt.extend(found)
        vals = nxt
    return vals


def _strict_eq(a: object, b: object) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isfinite(a) and math.isfinite(b) and a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_strict_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return set(a) == set(b) and all(_strict_eq(a[k], b[k]) for k in a)
    return a == b


def holds(value: object, op: str, want: object) -> bool:
    """Evaluate one [value, op, want] comparison strictly."""
    if op == "==":
        return _strict_eq(value, want)
    if op == "!=":
        return not _strict_eq(value, want)
    if op == "len":
        return isinstance(value, (list, str)) and isinstance(want, int) and not isinstance(want, bool) and len(value) == want
    if not (_is_finite_number(value) and _is_finite_number(want)):
        return False
    if op == "<":
        return value < want
    if op == "<=":
        return value <= want
    if op == ">":
        return value > want
    return value >= want if op == ">=" else False


def _resolve_operand(operand: object, args: list) -> tuple[bool, object]:
    if not is_arg_ref(operand):
        return True, operand
    ref = at_path(args, str(operand[ARG_KEY]))
    if ref is None or len(ref) != 1:
        return False, None
    return True, ref[0]


def property_failure(got: object, args: list, checks: list) -> str:
    """Return "" when all property checks hold, otherwise a concise failure reason."""
    for path, op, operand in checks:
        label = path or "(result)"
        got_vals = at_path(got, path)
        if got_vals is None:
            return f"property {label}: path not found"
        ok_arg, want = _resolve_operand(operand, args)
        if not ok_arg:
            return f"property {label}: argument path not found"
        for val in got_vals:
            if not holds(val, op, want):
                return f"property {label} {op} {json.dumps(want, ensure_ascii=False)} failed: got {json.dumps(val, ensure_ascii=False)}"
    return ""


def evaluate_rows(rows: list[dict]) -> None:
    """Evaluate property cases in-place on exam rows that carry `_raw`."""
    for row in rows:
        has_raw = "_raw" in row
        raw = row.pop("_raw", None)
        non_finite = bool(row.pop("_non_finite", False))
        want = row.get("預期")
        if not (has_raw and isinstance(want, dict) and KEY in want):
            continue
        if non_finite:
            why = "property check failed: result contains NaN or Infinity"
        else:
            why = property_failure(raw, row.get("參數") or [], want[KEY])
        row["對"] = why == ""
        if why:
            row["給了"] = f"{row['給了']} ({why})"
