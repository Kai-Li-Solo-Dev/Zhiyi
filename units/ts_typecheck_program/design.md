## Unit: ts_typecheck_program

Pure TypeScript typecheck program generator for `exam.py`. No filesystem/subprocess I/O.

### build_args
- 拿到：case: dict
- 交出：str
- 要做的事：
  1. 令 params = case.get("參數") or []。
  2. 回傳 ", ".join(json.dumps(item, ensure_ascii=False) for item in params)。
- 例子：
  - build_args({"參數": [1, "a"]}) == '1, "a"'
  - build_args({"參數": None}) == ""
  - build_args({}) == ""

### is_throw_case
- 拿到：case: dict
- 交出：bool
- 要做的事：
  1. 令 want = case.get("預期")。
  2. 回傳 isinstance(want, dict) and "丟出" in want。
- 例子：
  - is_throw_case({"預期": {"丟出": "x"}}) == True
  - is_throw_case({"預期": 5}) == False
  - is_throw_case({}) == False

### is_prop_case
- 拿到：case: dict
- 交出：bool
- 要做的事：
  1. 令 want = case.get("預期")。
  2. 回傳 isinstance(want, dict) and "性質" in want。
- 例子：
  - is_prop_case({"預期": {"性質": []}}) == True
  - is_prop_case({"預期": {"丟出": "x"}}) == False
  - is_prop_case({"預期": 5}) == False

### typed_flag
- 拿到：ret: str | None
- 交出：bool
- 要做的事：
  1. 回傳 (ret or "").strip() not in {"", "void"}。
- 例子：
  - typed_flag("") == False
  - typed_flag(None) == False
  - typed_flag("void") == False
  - typed_flag("number") == True

### needs_helper
- 拿到：case_block: str
- 交出：bool
- 要做的事：
  1. 回傳 "__zhiyi_prop(" in case_block or "__zhiyi_idx(" in case_block。
- 例子：
  - needs_helper("") == False
  - needs_helper('__zhiyi_prop(x, "a")') == True
  - needs_helper("__zhiyi_idx(x, 0)") == True

### helper_block
- 拿到：無
- 交出：str
- 要做的事：
  1. 回傳以下 6 行以 "\n" 連接（順序固定）：
     - type __ZhiyiKeys<T> = T extends unknown ? (T extends readonly unknown[] ? never : T extends object ? keyof T : never) : never;
     - type __ZhiyiAt<T, K extends PropertyKey> = T extends unknown ? (K extends keyof T ? T[K] : never) : never;
     - declare function __zhiyi_prop<T, K extends __ZhiyiKeys<NonNullable<T>>>(v: T, k: K): __ZhiyiAt<NonNullable<T>, K>;
     - type __ZhiyiArr<T> = Extract<NonNullable<T>, readonly unknown[]>;
     - type __ZhiyiElem<T, N extends number> = T extends readonly unknown[] ? T[N] : never;
     - declare function __zhiyi_idx<T, N extends number>(v: [__ZhiyiArr<T>] extends [never] ? never : T, n: N): __ZhiyiElem<__ZhiyiArr<T>, N>;
- 例子：
  - helper_block().split("\n")[0] == "type __ZhiyiKeys<T> = T extends unknown ? (T extends readonly unknown[] ? never : T extends object ? keyof T : never) : never;"
  - len(helper_block().split("\n")) == 6

### valid_path
- 拿到：path: any
- 交出：bool
- 要做的事：
  1. 若 not isinstance(path, str)，回傳 False。
  2. 若 path == ""，回傳 True。
  3. 對 path.split(".") 的每個 seg：若 re.fullmatch(r"(\*|\d+|[A-Za-z_][A-Za-z0-9_]*)", seg) is None，回傳 False。
  4. 回傳 True。
- 例子：
  - valid_path("") == True
  - valid_path("a.b") == True
  - valid_path("a.*") == True
  - valid_path("a.0") == True
  - valid_path("a..b") == False
  - valid_path("a-b") == False
  - valid_path(5) == False

### prop_expr
- 拿到：k: int, path: str
- 交出：str
- 要做的事：
  1. 令 expr = f"__zhiyi_got_{k}"。
  2. 令 segs = [] if path == "" else path.split(".")。
  3. 對 segs 的每個 seg：
     a. 若 seg == "*"：expr = f"__zhiyi_idx({expr}, 0 as number)"。
     b. 否則若 seg.isdigit()：expr = f"__zhiyi_idx({expr}, {seg})"。
     c. 否則：expr = f'__zhiyi_prop({expr}, "{seg}")'。
  4. 回傳 expr。
- 例子：
  - prop_expr(1, "") == "__zhiyi_got_1"
  - prop_expr(1, "a") == '__zhiyi_prop(__zhiyi_got_1, "a")'
  - prop_expr(1, "a.0") == '__zhiyi_idx(__zhiyi_prop(__zhiyi_got_1, "a"), 0)'
  - prop_expr(1, "a.*") == '__zhiyi_idx(__zhiyi_prop(__zhiyi_got_1, "a"), 0 as number)'

### prop_lines
- 拿到：name: str, k: int, checks: any
- 交出：list[str]
- 要做的事：
  1. 若 not isinstance(checks, list)，回傳 []。
  2. 令 result = []。
  3. 對 enumerate(checks, 1) 的每個 (i, check)：
     a. 若 not (isinstance(check, list) and len(check) == 3)：continue。
     b. 令 path = check[0]；若 not valid_path(path)：continue。
     c. 令 expr = prop_expr(k, path)。
     d. result.append(f"const __zhiyi_prop_{k}_{i} = {expr};")。
  4. 回傳 result。
- 例子：
  - prop_lines("f", 1, [["a.b", "eq", 1]]) == ['const __zhiyi_prop_1_1 = __zhiyi_prop(__zhiyi_prop(__zhiyi_got_1, "a"), "b");']
  - prop_lines("f", 1, "not a list") == []
  - prop_lines("f", 1, [["", "eq", 1]]) == ['const __zhiyi_prop_1_1 = __zhiyi_got_1;']

### case_lines
- 拿到：name: str, k: int, case: dict, typed: bool
- 交出：list[str]
- 要做的事：
  1. 若 is_throw_case(case) 為 True，回傳 []。
  2. 令 args = build_args(case)。
  3. 令 lines = [f"const __zhiyi_got_{k} = {name}({args});"]。
  4. 令 want = case.get("預期")。
  5. 若 typed 為 True 且 want is not None：
     a. 若 is_prop_case(case) 為 True：lines.extend(prop_lines(name, k, want.get("性質")))，否則 lines.append(f"const __zhiyi_want_{k}: Awaited<ReturnType<typeof {name}>> = {json.dumps(want, ensure_ascii=False)};")。
  6. 回傳 lines。
- 例子：
  - case_lines("f", 1, {"參數": [1, "a"], "預期": 5}, True) == ['const __zhiyi_got_1 = f(1, "a");', 'const __zhiyi_want_1: Awaited<ReturnType<typeof f>> = 5;']
  - case_lines("f", 1, {"參數": [], "預期": {"丟出": "e"}}, True) == []
  - case_lines("f", 2, {"參數": [], "預期": None}, True) == ['const __zhiyi_got_2 = f();']

### ts_typecheck_program
- 拿到：name: str, ret: str | None, types_txt: str, front: str, code: str, cases: list[dict] | None
- 交出：str
- 要做的事：
  1. 令 cs = cases or []（None 視為 []）。
  2. 令 typed = typed_flag(ret)。
  3. 令 all_lines = []；對 enumerate(cs, 1) 的每個 (k, case)：all_lines.extend(case_lines(name, k, case, typed))。
  4. 令 case_block = "\n".join(all_lines)（REQ-5：所有 case lines 以 "\n" 連接）。
  5. 令 parts = [helper_block()] * int(needs_helper(case_block))（helper 只在 case_block 含 "__zhiyi_prop(" 或 "__zhiyi_idx(" 時加入；用乘法避免三元分支）。
  6. 用 parts.extend(filter(None, [(s or "").strip() for s in (types_txt, front, code, case_block)])) 依序把「strip 後非空」的字串 strip 後加入 parts（REQ-4：把 `code` 併入輸出；空字串/None 自動略過）。
  7. 回傳 "\n\n".join(parts) + "\n"。
- 例子：
  - ts_typecheck_program("f", "", "", "", "", None) == "\n"
  - ts_typecheck_program("f", "", "T", "", "", []) == "T\n"
  - ts_typecheck_program("f", "", "", "", "", [{"參數": [], "預期": {"丟出": "x"}}]) == "\n"

## Requirement Coverage
- 1: ts_typecheck_program, case_lines, typed_flag, needs_helper, helper_block
- 2: case_lines, build_args, is_throw_case, is_prop_case, prop_lines
- 3: prop_lines, valid_path, prop_expr
- 4: ts_typecheck_program
- 5: ts_typecheck_program
