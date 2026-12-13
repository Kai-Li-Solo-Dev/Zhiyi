[PASS] kp-audit review_diag_core (87.5s)

0. Spec Self-Contradictions & Precision Traps:
- No internal contradictions found. The distinction between `_format_side` (truncating at 8 for the `detail` string) and `_truncate_display` (truncating at 10 for the `patch` JSON) is clearly defined and consistent with the requirements for different output formats.
- Boundary rules for `check_method` (mixed keys) and `check_files` (sorting vs. equality) are explicitly handled in `design.md`.

1. Field / Naming / Spec Drift:
- No drift detected. All keys (`方式`, `method`, `結構驗證`, `structure_review`, `單元`, `unit`, `歸屬理由`, `reason`, `變更檔案`, `changed_files`) are consistently mapped between `spec.md` and `design.md`.

2. Redundancy or Over-Engineering:
- The unit is lean. The separation of `_format_side` and `_truncate_display` is necessary to satisfy the different truncation requirements (8 vs 10) for the `detail` string and the `patch` JSON respectively.

3. Business Logic / Mutual-Exclusion Bugs:
- `check_method` correctly implements the priority of mixed-key detection before falling back to the default `key` lookup.
- `check_files` correctly prioritizes the `not staged` check and the `not isinstance(cur_files, list)` check before performing equality or sorting checks.
- `diagnose_review` correctly uses `list(filter(None, ...))` to aggregate issues without using forbidden list comprehensions.

4. Missing Critical Edge-Case Tests:
- `check_method`: Covers `None` values, non-string types, both keys present, and mixed-key priority.
- `check_files`: Covers `None` input, string input, empty staged list, and various truncation scenarios for both missing and extra files.
- `diagnose_review`: Covers `structure_review` as `None`, `str`, or `list`, and `changed_files` at exactly 10 items (no truncation) and 11+ items (truncation).

5. Requirement-by-Requirement Audit:
REQ-1: PASS - `check_method` logic for mixed keys and default fallback is fully implemented in `design.md` and verified in `cases_check_method.json`.
REQ-2: PASS - `check_files` handles sorting, missing/extra calculation, and `_format_side` truncation as specified; verified in `cases_check_files.json`.
REQ-3: PASS - `diagnose_review` orchestrates all sub-checks, handles `sr_key` resolution, builds the nested patch, and formats the multi-line message correctly; verified in `cases_diagnose_review.json`.

VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/repos/Zunft/units/review_diag_core`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
