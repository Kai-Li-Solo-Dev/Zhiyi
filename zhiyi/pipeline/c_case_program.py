from typing import Any


def stub_text() -> str:
    lines = [
        'static int judge1_case = 0;',
        'static void judge1_stub_reached(void) __attribute__((noreturn));',
        'static void judge1_stub_reached(void) { printf("JUDGE1\\t%d\\tfalse\\tstopped: ZHIYI_STUB\\n", judge1_case); fflush(stdout); exit(0); }',
    ]
    return "\n".join(lines)


def join_parts(parts):
    kept = [s for s in ((p if p is not None else "").strip("\n") for p in parts) if s]
    return "\n\n".join(kept) + "\n"


def arg_text(params):
    params = params or []
    return ", ".join(str(a) for a in params)


def is_watch(looks: Any, wants: Any) -> bool:
    return isinstance(looks, list) and isinstance(wants, list) and len(looks) == len(wants)


def case_shape(case):
    looks = case.get("看")
    wants = case.get("預期")
    if looks is None:
        return "value" if isinstance(wants, str) else "bad"
    return "watch" if is_watch(looks, wants) else "bad"


def case_tol(case):
    tol = case.get("差多少以內")
    return -1 if tol is None else tol


def compare_expr(want, tol):
    return "(got == (" + want + ")) || (got != got && (" + want + ") != (" + want + "))" if tol < 0 else "judge1_same((double)got, (double)(" + want + "), " + str(tol) + ")"


def print_line(n):
    return '        printf("JUDGE1\\t' + str(n) + '\\t%s\\t%s\\n", ok ? "true" : "false", judge1_buf);'


def error_block(n):
    return "\n".join([
        "    if (k == " + str(n) + ") {",
        '#error "case ' + str(n) + ': use either no 看 with one 預期 string, or 看 and 預期 lists of the same length"',
        "    }",
    ])


def value_lines(name, args, want, tol):
    call = name + "(" + args + ")"
    return [
        "        __typeof__(" + call + ") got = " + call + ";",
        "        int ok = " + compare_expr(want, tol) + ";",
        "        JUDGE1_SHOW(got);",
    ]


def watch_line(look, want, tol, j):
    e = compare_expr(want, tol)
    same = "(" + e + ")" if tol < 0 else e
    put = 'judge1_put(", "); ' if j > 0 else ""
    return "        { __typeof__(" + look + ") got = " + look + "; ok = ok && " + same + "; " + put + "JUDGE1_SHOW(got); }"


def watch_lines(name, args, looks, wants, tol):
    return ["        " + name + "(" + args + ");", "        int ok = 1;"] + [watch_line(look, str(want), tol, j) for j, (look, want) in enumerate(zip(looks, wants))]


def case_block(name, n, case):
    shape = case_shape(case)
    if shape == "bad":
        return error_block(n)
    args = arg_text(case.get("參數"))
    tol = case_tol(case)
    lines = ["    if (k == " + str(n) + ") {"]
    if case.get("準備"):
        lines.append("        " + str(case.get("準備")))
    if shape == "value":
        lines.extend(value_lines(name, args, case.get("預期"), tol))
    else:
        lines.extend(watch_lines(name, args, case.get("看"), case.get("預期"), tol))
    lines.append(print_line(n))
    lines.append("    }")
    return "\n".join(lines)


def c_program(head, name, types, front, code, cases):
    if cases is None:
        cases = []
    main_head = "int main(int argc, char **argv) {\n    int k = argc > 1 ? atoi(argv[1]) : 0;\n    judge1_case = k;"
    parts = [head, stub_text(), types, front, code, main_head] + [case_block(name, i, c) for i, c in enumerate(cases, 1)] + ["    return 0;\n}"]
    return join_parts(parts)
