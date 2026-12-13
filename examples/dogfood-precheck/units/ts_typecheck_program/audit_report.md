[PASS] kp-audit ts_typecheck_program (80.8s)

0. Spec Self-Contradictions & Precision Traps: None found. The logic for `k` (absolute position in list) vs. output (skipping throw cases) is consistent between `spec.md` and `design.md`.

1. Field / Naming / Spec Drift: None. The data flow from `ts_typecheck_program` through `all_case_lines` to `case_lines` and `arg_text` preserves the required order and naming conventions.

2. Redundancy or Over-Engineering: None. The decomposition into `is_throw_case`, `arg_text`, and `has_typed_return` is necessary to stay within the complexity limits (CC <= 6) while maintaining readability.

3. Business Logic / Mutual-Exclusion Bugs:
- `has_typed_return` correctly handles the `void` vs `Promise<void>` distinction by using exact string matching after stripping.
- `is_throw_case` correctly identifies the `丟出` key even if other keys exist in the dictionary.
- `all_case_lines` correctly preserves the `k` index for all cases (including throws) to ensure that a `__zhiyi_got_3` error maps to the 3rd item in the JSON array, even if the 2nd item was a throw case.

4. Missing Critical Edge-Case Tests:
- `arg_text` with `None` input: Handled (returns `""`).
- `ts_typecheck_program` with all `None` inputs: Handled (returns `"\n"`).
- `has_typed_return` with `\tvoid\n`: Handled (strips to `void`, returns `False`).
- `is_throw_case` with `{"丟出": null}`: Handled (returns `True`).

5. Requirement-by-Requirement Audit:
REQ-1: PASS - `ts_typecheck_program` signature matches `spec.md` exactly in `design.md`.
REQ-2: PASS - `all_case_lines` uses `enumerate(cases, 1)` for `k`; `case_lines` skips output if `is_throw_case` is true.
REQ-3: PASS - `case_lines` checks `has_typed_return` and `want is not None` before appending the `want` line; uses `Awaited<ReturnType<typeof ...>>`.
REQ-4: PASS - `ts_typecheck_program` joins `types_txt`, `front`, `code`, and `block` with `\n\n` after stripping and filtering empty strings, ending with `\n`.

VERDICT: PASS

---
Next: `zhiyi build-unit ~/products/zhiyi-precheck/units/ts_typecheck_program`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
