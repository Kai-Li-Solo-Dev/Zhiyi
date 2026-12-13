import json
from typing import Any


def is_throw_case(case):
    want = case.get("預期")
    return isinstance(want, dict) and "丟出" in want


def arg_text(params):
    if params is None:
        params = []
    return ", ".join(json.dumps(item, ensure_ascii=False) for item in params)


def has_typed_return(ret):
    stripped = (ret or "").strip()
    return stripped not in {"", "void"}


def case_lines(name, k, case, typed):
    if is_throw_case(case):
        return []
    got = "const __zhiyi_got_" + str(k) + " = " + name + "(" + arg_text(case.get("參數")) + ");"
    lines = [got]
    want = case.get("預期")
    if typed and want is not None:
        lines.append("const __zhiyi_want_" + str(k) + ": Awaited<ReturnType<typeof " + name + ">> = " + json.dumps(want, ensure_ascii=False) + ";")
    return lines


def all_case_lines(name, ret, cases):
    if cases is None:
        cases = []
    typed = has_typed_return(ret)
    result = []
    for k, case in enumerate(cases, 1):
        result.extend(case_lines(name, k, case, typed))
    return result


def ts_typecheck_program(name, ret, types_txt, front, code, cases):
    block = "\n".join(all_case_lines(name, ret, cases))
    parts = [types_txt, front, code, block]
    stripped = [("" if p is None else p).strip() for p in parts]
    kept = [p for p in stripped if p]
    return "\n\n".join(kept) + "\n"
