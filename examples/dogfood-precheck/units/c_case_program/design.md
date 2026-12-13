# c_case_program Design

Builds the text of the C exam program `main.c`. This is pure string building with the standard library only. It does not run gcc and does not touch files.

Notation used below: in every Python string literal, `\\t` and `\\n` mean the two-character C escapes, a backslash followed by `t` or `n`. A plain `\n` means a real newline character.

## Dry run (value + watch + bad, end-to-end)
`c_program("#include <stdio.h>", "add", "", "", "int add(int a,int b){return a+b;}", cases)` with these cases:
- case 1: `{"參數": [1, 2], "預期": "3"}`
- case 2: `{"參數": ["p"], "看": ["p.x", "p.y"], "預期": ["1", "2"], "準備": "struct P p = {0};", "差多少以內": 0.01}`
- case 3: `{"參數": [], "看": "p.x", "預期": "1"}`

The output is the following parts, joined by `"\n\n"`, plus a final `"\n"`. `types` and `front` are empty, so they are skipped.

```
#include <stdio.h>

static int judge1_case = 0;
static void judge1_stub_reached(void) __attribute__((noreturn));
static void judge1_stub_reached(void) { printf("JUDGE1\t%d\tfalse\tstopped: ZHIYI_STUB\n", judge1_case); fflush(stdout); exit(0); }

int add(int a,int b){return a+b;}

int main(int argc, char **argv) {
    int k = argc > 1 ? atoi(argv[1]) : 0;
    judge1_case = k;

    if (k == 1) {
        __typeof__(add(1, 2)) got = add(1, 2);
        int ok = (got == (3)) || (got != got && (3) != (3));
        JUDGE1_SHOW(got);
        printf("JUDGE1\t1\t%s\t%s\n", ok ? "true" : "false", judge1_buf);
    }

    if (k == 2) {
        struct P p = {0};
        add(p);
        int ok = 1;
        { __typeof__(p.x) got = p.x; ok = ok && judge1_same((double)got, (double)(1), 0.01); JUDGE1_SHOW(got); }
        { __typeof__(p.y) got = p.y; ok = ok && judge1_same((double)got, (double)(2), 0.01); judge1_put(", "); JUDGE1_SHOW(got); }
        printf("JUDGE1\t2\t%s\t%s\n", ok ? "true" : "false", judge1_buf);
    }

    if (k == 3) {
#error "case 3: use either no 看 with one 預期 string, or 看 and 預期 lists of the same length"
    }

    return 0;
}
```

## Functions

### stub_text
- 拿到：（無）
- 交出：str, the 3 stub support lines joined by "\n", with no leading or trailing newline
- 要做的事：takes no parameters; the signature is `stub_text() -> str`. Return a list of three fixed Python string literals joined by `"\n"`. Use a fixed list of lines, not concatenation logic. Line 1 is exactly `static int judge1_case = 0;`. Line 2 is exactly `static void judge1_stub_reached(void) __attribute__((noreturn));`. Line 3 is exactly the Python literal `'static void judge1_stub_reached(void) { printf("JUDGE1\\t%d\\tfalse\\tstopped: ZHIYI_STUB\\n", judge1_case); fflush(stdout); exit(0); }'`. Inside that literal, `\\t` and `\\n` stay as the two-character C escapes (backslash + letter) in the output text. There are no branches.
- 例子：`stub_text().splitlines()[0] == "static int judge1_case = 0;"`; `len(stub_text().split("\n")) == 3`; `"\\tstopped: ZHIYI_STUB\\n" in stub_text()` is True, meaning the backslashes appear literally in the text.

### join_parts
- 拿到：parts: list[str | None]
- 交出：str, the joined program text ending with exactly one "\n"
- 要做的事：treat a None part as `""`. Strip each part with `.strip("\n")`, which removes only newline characters, never spaces. Keep only the parts that are non-empty after stripping. Use a list comprehension for this, not a loop with if/else. Return `"\n\n".join(kept) + "\n"`.
- 例子：`join_parts(["\nA\n", "", None, "  B", "C\n\n"]) == "A\n\n  B\n\nC\n"`; `join_parts([]) == "\n"`; `join_parts(["\n\n"]) == "\n"`.

### arg_text
- 拿到：params: list | None
- 交出：str, the argument text
- 要做的事：treat None as `[]`, using `params or []`. Return `", ".join(str(a) for a in params)`. Use a generator expression with no branches.
- 例子：`arg_text([1, 2]) == "1, 2"`; `arg_text(["p", "\"x\""]) == "p, \"x\""`; `arg_text([]) == ""`; `arg_text(None) == ""`; `arg_text([True, 1.5]) == "True, 1.5"`.

### is_watch
- 拿到：looks: Any, wants: Any
- 交出：bool, True when the case has the watch shape
- 要做的事：return the single boolean expression `isinstance(looks, list) and isinstance(wants, list) and len(looks) == len(wants)`. Do not use an if statement.
- 例子：`is_watch(["a", "b"], ["1", "2"]) is True`; `is_watch(["a"], ["1", "2"]) is False`; `is_watch("a", ["1"]) is False`; `is_watch(None, "1") is False`; `is_watch([], []) is True`.

### case_shape
- 拿到：case: dict
- 交出：str, one of "value", "watch", "bad"
- 要做的事：set `looks = case.get("看")` and `wants = case.get("預期")`. If `looks is None`, return `"value"` when `isinstance(wants, str)`, otherwise `"bad"`. Otherwise, call the sibling `is_watch(looks, wants)` and return `"watch"` when it is True, otherwise `"bad"`. Use two conditional expressions and do not re-implement the list checks.
- 例子：`case_shape({"預期": "3"}) == "value"`; `case_shape({"看": None, "預期": "3"}) == "value"`; `case_shape({"預期": 3}) == "bad"`; `case_shape({}) == "bad"`; `case_shape({"看": ["a"], "預期": ["1"]}) == "watch"`; `case_shape({"看": ["a"], "預期": ["1", "2"]}) == "bad"`; `case_shape({"看": "a", "預期": "1"}) == "bad"`; `case_shape({"看": ["a"], "預期": "1"}) == "bad"`.

### case_tol
- 拿到：case: dict
- 交出：int | float, the tolerance, where -1 means exact comparison
- 要做的事：set `tol = case.get("差多少以內")`. Return `-1` when `tol is None`, otherwise return `tol` unchanged. Use one conditional expression.
- 例子：`case_tol({}) == -1`; `case_tol({"差多少以內": None}) == -1`; `case_tol({"差多少以內": 0.01}) == 0.01`; `case_tol({"差多少以內": 0}) == 0`.

### compare_expr
- 拿到：want: str, tol: int | float
- 交出：str, the C comparison expression, unwrapped
- 要做的事：if `tol < 0`, return `"(got == (" + want + ")) || (got != got && (" + want + ") != (" + want + "))"`. Otherwise return `"judge1_same((double)got, (double)(" + want + "), " + str(tol) + ")"`. Use one conditional expression.
- 例子：`compare_expr("3", -1) == "(got == (3)) || (got != got && (3) != (3))"`; `compare_expr("1.5", 0.01) == "judge1_same((double)got, (double)(1.5), 0.01)"`; `compare_expr("x", 0) == "judge1_same((double)got, (double)(x), 0)"`.

### print_line
- 拿到：n: int
- 交出：str, the indented printf line for case n
- 要做的事：return `'        printf("JUDGE1\\t' + str(n) + '\\t%s\\t%s\\n", ok ? "true" : "false", judge1_buf);'`. The line has 8 leading spaces, and `\\t` / `\\n` are the two-character C escapes (a literal backslash in the output). There are no branches.
- 例子：`print_line(1) == '        printf("JUDGE1\\t1\\t%s\\t%s\\n", ok ? "true" : "false", judge1_buf);'`; `print_line(12)` contains `JUDGE1\\t12\\t`.

### error_block
- 拿到：n: int
- 交出：str, 3 lines joined by "\n", with no trailing newline
- 要做的事：return `"\n".join([...])` of a fixed list of 3 lines. Line 1 is `"    if (k == " + str(n) + ") {"`. Line 2 is `'#error "case ' + str(n) + ': use either no 看 with one 預期 string, or 看 and 預期 lists of the same length"'`, with no indentation. Line 3 is `"    }"`. There are no branches.
- 例子：`error_block(3) == '    if (k == 3) {\n#error "case 3: use either no 看 with one 預期 string, or 看 and 預期 lists of the same length"\n    }'`.

### value_lines
- 拿到：name: str, args: str, want: str, tol: int | float
- 交出：list[str], 3 indented lines
- 要做的事：set `call = name + "(" + args + ")"`. Return a fixed 3-item list:
  1. `"        __typeof__(" + call + ") got = " + call + ";"`
  2. `"        int ok = " + compare_expr(want, tol) + ";"`, calling the sibling `compare_expr` and not re-implementing it
  3. `"        JUDGE1_SHOW(got);"`

  There are no branches. All lines have 8 leading spaces.
- 例子：`value_lines("add", "1, 2", "3", -1) == ["        __typeof__(add(1, 2)) got = add(1, 2);", "        int ok = (got == (3)) || (got != got && (3) != (3));", "        JUDGE1_SHOW(got);"]`; `value_lines("f", "", "0.5", 0.01)[1] == "        int ok = judge1_same((double)got, (double)(0.5), 0.01);"`; `value_lines("f", "", "1", -1)[0] == "        __typeof__(f()) got = f();"`.

### watch_line
- 拿到：look: str, want: str, tol: int | float, j: int
- 交出：str, one indented watch line
- 要做的事：set `e = compare_expr(want, tol)`, calling the sibling. Set `same = "(" + e + ")"` if `tol < 0`, else `e`. Set `put = 'judge1_put(", "); '` if `j > 0`, else `""`. Return `"        { __typeof__(" + look + ") got = " + look + "; ok = ok && " + same + "; " + put + "JUDGE1_SHOW(got); }"`. Use two conditional expressions.
- 例子：`watch_line("p.x", "1", -1, 0) == "        { __typeof__(p.x) got = p.x; ok = ok && ((got == (1)) || (got != got && (1) != (1))); JUDGE1_SHOW(got); }"`; `watch_line("p.y", "2", 0.01, 1) == '        { __typeof__(p.y) got = p.y; ok = ok && judge1_same((double)got, (double)(2), 0.01); judge1_put(", "); JUDGE1_SHOW(got); }'`.

### watch_lines
- 拿到：name: str, args: str, looks: list, wants: list, tol: int | float
- 交出：list[str], the indented lines of the watch-shape body
- 要做的事：start with the fixed list `["        " + name + "(" + args + ");", "        int ok = 1;"]`. Then extend it with a list comprehension: `[watch_line(look, str(want), tol, j) for j, (look, want) in enumerate(zip(looks, wants))]`. This calls the sibling `watch_line` for each pair `(look, want)` at position j, and `want` is passed through `str()`. Return the combined list. Empty `looks` gives only the 2 fixed lines.
- 例子：`watch_lines("add", "p", ["p.x"], ["1"], -1) == ["        add(p);", "        int ok = 1;", "        { __typeof__(p.x) got = p.x; ok = ok && ((got == (1)) || (got != got && (1) != (1))); JUDGE1_SHOW(got); }"]`; `watch_lines("f", "", [], [], -1) == ["        f();", "        int ok = 1;"]`; `watch_lines("f", "", ["a", "b"], ["1", "2"], -1)[3]` contains `judge1_put(", "); `.

### case_block
- 拿到：name: str, n: int, case: dict
- 交出：str, the case block lines joined by "\n", with no trailing newline
- 要做的事：
  1. Set `shape = case_shape(case)`. If `shape == "bad"`, return `error_block(n)`.
  2. Set `args = arg_text(case.get("參數"))` and `tol = case_tol(case)`.
  3. Set `lines = ["    if (k == " + str(n) + ") {"]`.
  4. If `case.get("準備")` is truthy, append `"        " + str(case.get("準備"))`.
  5. If `shape == "value"`, extend with `value_lines(name, args, case.get("預期"), tol)`. Otherwise extend with `watch_lines(name, args, case.get("看"), case.get("預期"), tol)`.
  6. Append `print_line(n)` and then `"    }"`.
  7. Return `"\n".join(lines)`.

  Call the sibling helpers and do not re-implement them.
- 例子：
  - `case_block("add", 1, {"參數": [1, 2], "預期": "3"}) == "    if (k == 1) {\n        __typeof__(add(1, 2)) got = add(1, 2);\n        int ok = (got == (3)) || (got != got && (3) != (3));\n        JUDGE1_SHOW(got);\n" + print_line(1) + "\n    }"`
  - `case_block("f", 2, {"參數": [], "看": ["a"], "預期": ["1", "2"]}) == error_block(2)`
  - `case_block("f", 4, {"參數": None, "預期": "1", "準備": None, "看": None})` has no 準備 line and its 2nd line is `"        __typeof__(f()) got = f();"`
  - `case_block("f", 5, {"參數": ["p"], "看": ["p.x"], "預期": ["1"], "準備": "int q = 0;"}).split("\n")[1] == "        int q = 0;"`

### c_program
- 拿到：head: str, name: str, types: str | None, front: str | None, code: str | None, cases: list[dict] | None
- 交出：str, the full `main.c` text ending with exactly one "\n"
- 要做的事：
  1. Treat `cases` None as `[]`.
  2. Set `main_head = "int main(int argc, char **argv) {\n    int k = argc > 1 ? atoi(argv[1]) : 0;\n    judge1_case = k;"`. Here `\n` is a real newline character.
  3. Build `parts = [head, stub_text(), types, front, code, main_head] + [case_block(name, i, c) for i, c in enumerate(cases, 1)] + ["    return 0;\n}"]`. Cases are numbered from 1.
  4. Return `join_parts(parts)`. That sibling does the newline stripping, skips empty or None parts, joins with `"\n\n"` and adds the final `"\n"`.

  There are no other branches.
- 例子：
  - `c_program("H", "f", "", "", "", []) == "H\n\n" + stub_text() + "\n\nint main(int argc, char **argv) {\n    int k = argc > 1 ? atoi(argv[1]) : 0;\n    judge1_case = k;\n\n    return 0;\n}\n"`
  - `c_program("H", "f", None, None, None, None)` equals the same text as the previous example.
  - `c_program("H\n", "add", "\ntypedef int T;\n", "", "int add(int a,int b){return a+b;}", [{"參數": [1, 2], "預期": "3"}])` equals `"H\n\n" + stub_text() + "\n\ntypedef int T;\n\nint add(int a,int b){return a+b;}\n\nint main(int argc, char **argv) {\n    int k = argc > 1 ? atoi(argv[1]) : 0;\n    judge1_case = k;\n\n" + case_block("add", 1, {"參數": [1, 2], "預期": "3"}) + "\n\n    return 0;\n}\n"`
  - The result for any input ends with `"    return 0;\n}\n"`.

## Requirement Coverage
- 1: c_program, arg_text, case_tol, case_shape
- 2: stub_text, c_program
- 3: join_parts, c_program, case_block
- 4: case_block, case_shape, is_watch, arg_text, case_tol, compare_expr, value_lines, watch_lines, watch_line, print_line, error_block
