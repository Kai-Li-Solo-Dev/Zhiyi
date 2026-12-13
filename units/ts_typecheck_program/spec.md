# ts_typecheck_program Specification

## Goal
- Build the text of a TypeScript file (`check.ts`) that `exam.py` feeds to `tsc --noEmit --strict` before Node runs the real exam.
- Support three case shapes:
  1. Throw cases (`預期` is a dict containing `"丟出"`) — skipped so deliberately invalid inputs do not cause false `tsc` errors.
  2. Exact-value cases — typed with `Awaited<ReturnType<typeof <name>>>`.
  3. Property-check cases (`預期` is a dict containing `"性質"`) — emit union-aware TypeScript helper calls (`__zhiyi_prop` / `__zhiyi_idx`) so discriminated union event fields (e.g. `events.0.zone` on `(PopEvent | WashEvent | VictoryEvent)[]`) pass `tsc --strict` while misspelled fields (e.g. `events.0.nope`) and non-array indexing still fail `tsc`.

## Requirements
1. **`ts_typecheck_program(name: str, ret: str, types_txt: str, front: str, code: str, cases: list[dict]) -> str`** — required entry point.
   - `ret` is the return type from `design.md` (`""` or `None` when absent).
   - `cases` is a list of dicts (treat `None` as `[]`); each case has `"參數"` (list of JSON values; treat `None` as `[]`) and `"預期"` (any JSON value).
   - Assemble the program from these stripped non-empty parts in order, joined by `"\n\n"` plus a trailing `"\n"`:
     - Helper block (only included if `"__zhiyi_prop("` or `"__zhiyi_idx("` appears in the generated case block; omitted otherwise), containing these exact 6 lines joined by `"\n"`:
       - `type __ZhiyiKeys<T> = T extends unknown ? (T extends readonly unknown[] ? never : T extends object ? keyof T : never) : never;`
       - `type __ZhiyiAt<T, K extends PropertyKey> = T extends unknown ? (K extends keyof T ? T[K] : never) : never;`
       - `declare function __zhiyi_prop<T, K extends __ZhiyiKeys<NonNullable<T>>>(v: T, k: K): __ZhiyiAt<NonNullable<T>, K>;`
       - `type __ZhiyiArr<T> = Extract<NonNullable<T>, readonly unknown[]>;`
       - `type __ZhiyiElem<T, N extends number> = T extends readonly unknown[] ? T[N] : never;`
       - `declare function __zhiyi_idx<T, N extends number>(v: [__ZhiyiArr<T>] extends [never] ? never : T, n: N): __ZhiyiElem<__ZhiyiArr<T>, N>;`
     - `types_txt`
     - `front`
     - `code`
     - All case lines joined by `"\n"`.
2. **`case_lines(name: str, k: int, case: dict, typed: bool) -> list[str]`** — required public helper (called directly by tests).
   - `k` is the 1-based position of `case` in `cases`.
   - If `預期` is a dict containing `"丟出"`, return `[]` (and do not reuse `k` for later cases).
   - Otherwise start with `f"const __zhiyi_got_{k} = {name}({args});"` where `args` joins `json.dumps(item, ensure_ascii=False)` for each item in `case.get("參數") or []` with `", "`.
   - When `typed` is True and `預期` is not `None`:
     - If `預期` is a dict containing `"性質"`, append property-check lines for each valid check in `預期.get("性質")`.
     - Otherwise append `f"const __zhiyi_want_{k}: Awaited<ReturnType<typeof {name}>> = {json.dumps(want, ensure_ascii=False)};"`.
   - `typed` is `True` when `(ret or "").strip()` is not in `{"", "void"}`.
3. **Property-check line generation** (`"性質"` list):
   - Ignore `"性質"` if it is not a `list`.
   - Iterate `enumerate(checks, 1)` so check index `i` starts at 1.
   - A check entry is included only if it is a `list` of length 3 and `check[0]` is a valid path string: `""` or dot-separated segments each matching `^(\*|\d+|[A-Za-z_][A-Za-z0-9_]*)$`.
   - For each valid check, emit `f"const __zhiyi_prop_{k}_{i} = {expr};"` where `expr` starts at `f"__zhiyi_got_{k}"` and for each segment `seg` in `([] if path == "" else path.split("."))`:
     - If `seg == "*"`: `expr = f"__zhiyi_idx({expr}, 0 as number)"`
     - Else if `seg.isdigit()`: `expr = f"__zhiyi_idx({expr}, {seg})"`
     - Else: `expr = f'__zhiyi_prop({expr}, "{seg}")'`

## Scope & Boundaries
- Pure text building using Python standard library only (`json`, `re`, `typing`); no external or `zhiyi.*` imports, no filesystem or subprocess I/O.
- Keep every function within Python build limits: cyclomatic complexity <= 6, nesting <= 3, <= 25 non-empty lines.
