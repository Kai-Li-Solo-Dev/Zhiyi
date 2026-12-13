import json
import re
from typing import Any


def build_args(case):
    params = case.get("參數") or []
    return ", ".join(json.dumps(item, ensure_ascii=False) for item in params)


def is_throw_case(case):
    want = case.get("預期")
    return isinstance(want, dict) and "丟出" in want


def is_prop_case(case):
    want = case.get("預期")
    return isinstance(want, dict) and "性質" in want


def typed_flag(ret):
    return (ret or "").strip() not in {"", "void"}


def needs_helper(case_block):
    return "__zhiyi_prop(" in case_block or "__zhiyi_idx(" in case_block


def helper_block():
    return "\n".join([
        "type __ZhiyiKeys<T> = T extends unknown ? (T extends readonly unknown[] ? never : T extends object ? keyof T : never) : never;",
        "type __ZhiyiAt<T, K extends PropertyKey> = T extends unknown ? (K extends keyof T ? T[K] : never) : never;",
        "declare function __zhiyi_prop<T, K extends __ZhiyiKeys<NonNullable<T>>>(v: T, k: K): __ZhiyiAt<NonNullable<T>, K>;",
        "type __ZhiyiArr<T> = Extract<NonNullable<T>, readonly unknown[]>;",
        "type __ZhiyiElem<T, N extends number> = T extends readonly unknown[] ? T[N] : never;",
        "declare function __zhiyi_idx<T, N extends number>(v: [__ZhiyiArr<T>] extends [never] ? never : T, n: N): __ZhiyiElem<__ZhiyiArr<T>, N>;",
    ])


def valid_path(path):
    if not isinstance(path, str):
        return False
    if path == "":
        return True
    for seg in path.split("."):
        if re.fullmatch(r"(\*|\d+|[A-Za-z_][A-Za-z0-9_]*)", seg) is None:
            return False
    return True


def prop_expr(k, path):
    expr = f"__zhiyi_got_{k}"
    segs = [] if path == "" else path.split(".")
    for seg in segs:
        if seg == "*":
            expr = f"__zhiyi_idx({expr}, 0 as number)"
        elif seg.isdigit():
            expr = f"__zhiyi_idx({expr}, {seg})"
        else:
            expr = f'__zhiyi_prop({expr}, "{seg}")'
    return expr


def prop_lines(name, k, checks):
    if not isinstance(checks, list):
        return []
    result = []
    for i, check in enumerate(checks, 1):
        if not (isinstance(check, list) and len(check) == 3):
            continue
        path = check[0]
        if not valid_path(path):
            continue
        expr = prop_expr(k, path)
        result.append(f"const __zhiyi_prop_{k}_{i} = {expr};")
    return result


def case_lines(name, k, case, typed):
    if is_throw_case(case):
        return []
    args = build_args(case)
    lines = [f"const __zhiyi_got_{k} = {name}({args});"]
    want = case.get("預期")
    if typed is True and want is not None:
        if is_prop_case(case) is True:
            lines.extend(prop_lines(name, k, want.get("性質")))
        else:
            lines.append(f"const __zhiyi_want_{k}: Awaited<ReturnType<typeof {name}>> = {json.dumps(want, ensure_ascii=False)};")
    return lines


def ts_typecheck_program(name, ret, types_txt, front, code, cases):
    cs = cases or []
    typed = typed_flag(ret)
    all_lines = []
    for k, case in enumerate(cs, 1):
        all_lines.extend(case_lines(name, k, case, typed))
    case_block = "\n".join(all_lines)
    parts = [helper_block()] * int(needs_helper(case_block))
    parts.extend(filter(None, [(s or "").strip() for s in (types_txt, front, code, case_block)]))
    return "\n\n".join(parts) + "\n"
