# ts_typecheck_program design

Pure text building with the standard library only (`json`). It does not run tsc or node, does not touch files, and does no checking; tsc is the judge.

Dry run. Inputs:
- `name="add"`, `ret="number"`, `types_txt=""`, `front=""`, `code="export function add(a: number, b: number): number { return a + b; }"`
- `cases=[{"參數":[1,2],"預期":3},{"參數":[null,1],"預期":{"丟出":"x"}},{"參數":["é"],"預期":None}]`

Steps:
- `is_throw_case` gives False, True, False.
- `case_lines("add", 1, cases[0], True)` gives `["const __zhiyi_got_1 = add(1, 2);", "const __zhiyi_want_1: Awaited<ReturnType<typeof add>> = 3;"]`.
- Case 2 is a throw case and is skipped. Number 2 is not reused.
- `case_lines("add", 3, cases[2], True)` gives `['const __zhiyi_got_3 = add("é");']`. There is no want line because `預期` is None.
- `ts_typecheck_program` joins the code and the case block with `"\n\n"` and adds a final `"\n"`.

JSON text is always produced inside `arg_text` / `case_lines` via `json.dumps(x, ensure_ascii=False)`. Python `None` becomes `null` there. No other function converts values.

### is_throw_case
- 拿到：case: dict
- 交出：bool
- 要做的事：Read `want = case.get("預期")`; return `isinstance(want, dict) and "丟出" in want`. This is a single boolean expression with no if-chain; any other value (None, number, list, dict without `丟出`) returns False.
- 例子：`{"參數":[null],"預期":{"丟出":"bad"}}` → True; `{"參數":[1],"預期":{"a":1}}` → False; `{"參數":[1],"預期":None}` → False; `{"參數":[1],"預期":3}` → False; `{"參數":[]}` → False

### arg_text
- 拿到：params: list | None
- 交出：str
- 要做的事：If `params` is None, use `[]`; dump each item with `json.dumps(item, ensure_ascii=False)` in a generator; join the results with `", "`; return the joined string (`""` for an empty list).
- 例子：`[1, 2]` → `"1, 2"`; `["é", [1, 2], {"a": None}]` → `'"é", [1, 2], {"a": null}'`; `[]` → `""`; `None` → `""`; `[None, True]` → `"null, true"`

### has_typed_return
- 拿到：ret: str | None
- 交出：bool
- 要做的事：Treat None as `""`; strip it; return `stripped not in {"", "void"}`. The set membership check replaces an if/elif chain. Note `"Promise<void>"` returns True, because only exact `"void"` counts as untyped.
- 例子：`"number"` → True; `"  void "` → False; `""` → False; `None` → False; `"Promise<string>"` → True; `"string[]"` → True

### case_lines
- 拿到：name: str, k: int, case: dict, typed: bool
- 交出：list[str]
- 要做的事：Steps:
  - If `is_throw_case(case)` is True, return `[]`.
  - Build `got = "const __zhiyi_got_" + str(k) + " = " + name + "(" + arg_text(case.get("參數")) + ");"`, calling `arg_text` instead of re-implementing it.
  - Set `lines = [got]`.
  - Read `want = case.get("預期")`.
  - If `typed` is True and `want is not None`, append `"const __zhiyi_want_" + str(k) + ": Awaited<ReturnType<typeof " + name + ">> = " + json.dumps(want, ensure_ascii=False) + ";"`.
  - Return `lines`.
- 例子：
  - `("add", 1, {"參數":[1,2],"預期":3}, True)` → `["const __zhiyi_got_1 = add(1, 2);", "const __zhiyi_want_1: Awaited<ReturnType<typeof add>> = 3;"]`
  - `("f", 2, {"參數":[None],"預期":{"丟出":"x"}}, True)` → `[]`
  - `("f", 3, {"參數":["é"],"預期":None}, True)` → `['const __zhiyi_got_3 = f("é");']`
  - `("log", 4, {"參數":[],"預期":5}, False)` → `["const __zhiyi_got_4 = log();"]`
  - `("g", 5, {"參數":[1],"預期":{"a":[1,"b"]}}, True)` → `["const __zhiyi_got_5 = g(1);", 'const __zhiyi_want_5: Awaited<ReturnType<typeof g>> = {"a": [1, "b"]};']`

### all_case_lines
- 拿到：name: str, ret: str | None, cases: list[dict] | None
- 交出：list[str]
- 要做的事：Steps:
  - If `cases` is None, use `[]`.
  - Compute `typed = has_typed_return(ret)` once.
  - Loop `for k, case in enumerate(cases, 1)`. Numbering counts every case, including throw cases that produce no lines.
  - Extend a result list with `case_lines(name, k, case, typed)`.
  - Return the flat list in case order.
- 例子：
  - `("add", "number", [{"參數":[1,2],"預期":3},{"參數":[None],"預期":{"丟出":"e"}},{"參數":[0,0],"預期":0}])` → `["const __zhiyi_got_1 = add(1, 2);", "const __zhiyi_want_1: Awaited<ReturnType<typeof add>> = 3;", "const __zhiyi_got_3 = add(0, 0);", "const __zhiyi_want_3: Awaited<ReturnType<typeof add>> = 0;"]`
  - `("f", "void", [{"參數":[1],"預期":None}])` → `["const __zhiyi_got_1 = f(1);"]`
  - `("f", "", None)` → `[]`
  - `("f", "number", [])` → `[]`

### ts_typecheck_program
- 拿到：name: str, ret: str | None, types_txt: str | None, front: str | None, code: str | None, cases: list[dict] | None
- 交出：str
- 要做的事：Steps:
  - Build `block = "\n".join(all_case_lines(name, ret, cases))`, calling `all_case_lines` instead of re-implementing the loop.
  - Build the fixed list `parts = [types_txt, front, code, block]`. Keep this order: types_txt, front, code, case lines.
  - Treat each None as `""` and strip each part.
  - Keep only non-empty parts, using one comprehension: `[p for p in stripped if p]`.
  - Return `"\n\n".join(kept) + "\n"`. When everything is empty, the result is exactly `"\n"`.
  - Leave `code` as written apart from the strip; `export` is kept.
- 例子：
  - `("add", "number", "", "", "export function add(a: number, b: number): number { return a + b; }", [{"參數":[1,2],"預期":3}])` → `"export function add(a: number, b: number): number { return a + b; }\n\nconst __zhiyi_got_1 = add(1, 2);\nconst __zhiyi_want_1: Awaited<ReturnType<typeof add>> = 3;\n"`
  - `("f", "", "  type T = number;\n", None, "function f(x: T) {}", [{"參數":[1],"預期":None}])` → `"type T = number;\n\nfunction f(x: T) {}\n\nconst __zhiyi_got_1 = f(1);\n"`
  - `("f", "number", "", "", "", [{"參數":[None],"預期":{"丟出":"e"}}])` → `"\n"`
  - `("f", None, None, None, None, None)` → `"\n"`

## Requirement Coverage
- 1: ts_typecheck_program, all_case_lines, is_throw_case
- 2: case_lines, arg_text, all_case_lines, is_throw_case
- 3: case_lines, has_typed_return
- 4: ts_typecheck_program
