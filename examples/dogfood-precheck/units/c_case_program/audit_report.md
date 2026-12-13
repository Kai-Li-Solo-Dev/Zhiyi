[PASS] kp-audit c_case_program (89.7s)

0. Spec Self-Contradictions & Precision Traps (MANDATORY):
- `join_parts` specifies stripping `\n` but keeping spaces. `c_program` specifies `main_head` contains internal newlines. `join_parts` correctly handles this by only stripping the ends.
- `compare_expr` for `tol < 0` uses `(got != got && (want) != (want))` to handle NaN. This is a standard C idiom for NaN comparison.
- No float-precision traps found; `tol` is passed as a string/float to `judge1_same` which is a C function.
- No contradictions found.

1. Field / Naming / Spec Drift:
- No drift detected.

2. Redundancy or Over-Engineering:
- No redundancy detected.

3. Business Logic / Mutual-Exclusion Bugs:
- `case_shape` correctly distinguishes between "value" (None `看` + string `預期`) and "watch" (list `看` + list `預期`).
- `watch_line` correctly handles the `put` logic for `j > 0`.
- `c_program` correctly handles `None` for `types`, `front`, `code`, and `cases`.

4. Missing Critical Edge-Case Tests:
- `arg_text`: `[null]` -> `"None"` is tested.
- `case_shape`: `{"看": "a", "預期": "1"}` (string `看`) is tested as "bad".
- `case_shape`: `{"看": ["a"], "預期": "1"}` (list `看` + string `預期`) is tested as "bad".
- `case_shape`: `{"看": ["a"], "預期": ["1", "2"]}` (unequal lengths) is tested as "bad".
- `join_parts`: `["\n\n"]` -> `"\n"` is tested.
- `join_parts`: `["  ", "A"]` -> `"  \n\nA\n"` is tested (verifies spaces are kept).
- `compare_expr`: `tol = 0` is tested to use `judge1_same`.
- `compare_expr`: `tol = -0.5` is tested to use exact branch.

5. Requirement-by-Requirement Audit (MANDATORY):
REQ-1: PASS - `c_program` signature and `arg_text`, `case_tol`, `case_shape` logic are fully defined.
REQ-2: PASS - `stub_text` provides the exact 3 lines required.
REQ-3: PASS - `join_parts` handles stripping, skipping, and joining with `\n\n` + final `\n`.
REQ-4: PASS - `case_block` handles `準備`, `value` shape, `watch` shape, `error_block`, and `print_line` correctly.

VERDICT: PASS

---
Next: `zhiyi build-unit ~/products/zhiyi-precheck/units/c_case_program`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
