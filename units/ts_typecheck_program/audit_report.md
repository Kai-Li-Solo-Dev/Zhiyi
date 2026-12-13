[PASS] kp-audit ts_typecheck_program (84.5s)

0. Spec Self-Contradictions & Precision Traps:
- No internal contradictions found.
- Float-precision traps: N/A (Pure text/string manipulation).
- Boundary rules: `k` is explicitly 1-based in both `spec.md` and `design.md`. `needs_helper` correctly handles the `case_block` being empty (which happens if all cases are throw cases).
- `ts_typecheck_program` correctly handles `None` for `cases` and `ret` by normalizing to `[]` and `""` respectively.

1. Field / Naming / Spec Drift:
- No drift detected. `name`, `ret`, `types_txt`, `front`, `code`, `cases` are consistently used.
- `預期` and `性質` keys are consistently used as per the Japanese/Chinese requirements.

2. Redundancy or Over-Engineering:
- `needs_helper` uses `int(needs_helper(case_block))` to multiply the `helper_block` list. This is a clean way to handle the "only included if" requirement without complex branching.
- `prop_expr` logic correctly nests `__zhiyi_prop` and `__zhiyi_idx` calls.

3. Business Logic / Mutual-Exclusion Bugs:
- `case_lines` correctly skips `k` reuse for throw cases (it returns `[]` and the loop in `ts_typecheck_program` continues to the next `k`).
- `typed_flag` correctly excludes `""` and `"void"`.
- `prop_lines` correctly filters out checks that are not lists of length 3 or have invalid paths.
- `prop_expr` correctly distinguishes between `*` (wildcard), `isdigit()` (index), and others (property).

4. Missing Critical Edge-Case Tests:
- `valid_path` test cases cover: empty string, single segment, multi-segment, wildcard, numeric, leading underscore, double dots, hyphens, spaces, and non-string types.
- `needs_helper` test cases cover: empty string, no helper calls, `prop` calls, `idx` calls, and prefix-only strings without parentheses.
- `ts_typecheck_program` test cases cover: all empty/None, types only, throw only, typed exact value, property-triggered helper, void/None return types, and whitespace stripping.
- `prop_lines` test cases cover: non-list `性質`, None `性質`, empty list, valid/invalid paths, and mixed valid/invalid checks.

5. Requirement-by-Requirement Audit:
REQ-1: PASS - `ts_typecheck_program` correctly assembles parts, handles `None` inputs, and uses `"\n\n"` joiner with trailing `"\n"`.
REQ-2: PASS - `case_lines` correctly identifies throw cases, builds `got` lines, and handles `typed` logic for `want` vs `prop`.
REQ-3: PASS - `prop_lines` and `prop_expr` correctly implement the path-to-TS-expression logic including `*` and `isdigit()` checks.

VERDICT: PASS

---
Next: `zhiyi build-unit /tmp/zhiyi-property-checks/units/ts_typecheck_program`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
