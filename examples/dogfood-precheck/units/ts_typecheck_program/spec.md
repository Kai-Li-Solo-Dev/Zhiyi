# ts_typecheck_program Specification

## Goal
- Build the text of a TypeScript file that the runner gives to `tsc --noEmit` before node runs the real exam.
  Today's TypeScript runner reads case arguments from JSON at run time, so no type checker can see them; this file
  writes every case as a literal call, so tsc catches too many / too few arguments and wrong argument or expected
  types — for precheck (stub) and the real exam alike.
- Done when `ts_typecheck_program` passes its cases. The runner (shell) writes the file and runs tsc.

## Requirements
1. **`ts_typecheck_program(name: str, ret: str, types_txt: str, front: str, code: str, cases: list[dict]) -> str`** —
   required entry point. `ret` is the return type written in the design (`""` when none). Each case has `參數`
   (list of JSON values) and `預期` (JSON value; an object with key `丟出` means "throws").
2. One call line per case, where `k` is the case's own position in `cases` counting from 1 (so a tsc error on
   `__zhiyi_got_<k>` points straight at case `k`), with `args` = each `參數` item written with
   `json.dumps(item, ensure_ascii=False)` and joined by `", "`:
   `const __zhiyi_got_<k> = <name>(<args>);`
   A case whose `預期` is a dict containing `丟出` (it expects a throw) gets **no lines at all**, and its position is
   not reused: with cases 1, 2 (throw), 3 the lines are `__zhiyi_got_1` and `__zhiyi_got_3`. Such cases pass deliberately invalid input (for example `null` for an array) to test the
   function's own run-time checks, so type-checking them would only produce false alarms. Real use: 52 of the 161
   cases in the 8 TypeScript example units are throw cases; with real tsc (`--strict`) 38 errors came from their
   calls and none from the other 109 cases; the only other errors were 2 real bugs in unit code (Python's `None`
   used in a TypeScript type, `examples/bill-split`).
3. After it, one expected line `const __zhiyi_want_<k>: Awaited<ReturnType<typeof <name>>> = <json.dumps(預期, ensure_ascii=False)>;`
   (`Awaited` so an `async` function is compared with what it resolves to). No expected line when there is nothing
   typed to compare: `預期` is `None` (the runner turns
   `undefined` into `null`, so a typed `null` would be a false alarm), or `ret` stripped is `""` or `void`.
4. File = these parts, each stripped, empty ones skipped, joined by `"\n\n"`, plus a final `"\n"`: `types_txt`,
   `front`, `code` (as written — tsc reads `export` fine), then all case lines joined by `"\n"`.

## Scope & Boundaries
- Every function must stay within the Python limits checked at build: cyclomatic complexity (paths) <= 6, nesting <= 3, <= 25 non-empty lines. Each `and` / `or` and each comprehension `if` counts as a path; prefer a more basic data representation (sets, dicts, lists of fixed parts) over chains of conditions.
- Pure text building, standard library only (`json`); does not run tsc or node, does not touch files.
- No checking here; tsc is the judge. The tsc options and how its errors are reported belong to the runner.
