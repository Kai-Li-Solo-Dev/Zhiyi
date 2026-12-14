# Unit Design: `kp_exam_attrib_core`

- **Unit**: `kp_exam_attrib_core` (Layer 2 — Workflow Core, `#13` in DAG)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib + direct Layer-0/1/2 dependencies only, zero I/O)**:
  - `from typing import Any`
  - `from zhiyi.core.complexity_core import analyze_code, check_limits, default_limits`
  - `from zhiyi.core.fact_envelope_core import normalize_envelope, require_non_empty_str`
  - `from zhiyi.core.kp_prep_design_core import validate_acceptance_contract`
- **Complexity Budget (strict)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function (all 25 locked functions verified via `complexity_core.analyze_code` within `CC <= 6`, `nesting <= 2`, `lines <= 21`)
- **Function Count**: 5 public functions + 20 internal helpers = **25 total functions**

## 1. Module Constants (Exact Lock)

| Constant | Value / Definition | Purpose |
| --- | --- | --- |
| `ENVELOPE_SOURCE` | `"kp_exam_attrib_core"` | Canonical `FactEnvelope.source` emitted by attribution (SPEC-KPE-05) |
| `DEFAULT_SCHEMA_VERSION` | `"1.0.0"` | Default `FactEnvelope.schema_version` (SPEC-KPE-05) |
| `VALID_STUB_STATUSES` | `frozenset({"pass", "fail", "error", "harness_error"})` | Allowed `status` values in KP2a `stub_results` (SPEC-KPE-01) |
| `HARNESS_CRASH_ERRORS` | `frozenset({"SyntaxError", "ImportError", "ModuleNotFoundError", "IndentationError"})` | Exception names treated as KP2a harness crashes (SPEC-KPE-01) |
| `ATTRIBUTION_CATEGORIES` | `frozenset({"pass", "syntax_or_runtime", "logic_mismatch", "complexity_violation", "acceptance_failure", "missing_executable_proof"})` | Closed set of deterministic attribution categories (SPEC-KPE-05) |
| `BLAME_ROLES` | `frozenset({"none", "code_builder", "architect", "maintainer"})` | Closed set of deterministic blame roles (SPEC-KPE-05) |
| `_KP3_REQUIRED_KEYS` | `("all_passed", "passed", "failed", "error_count", "failures")` | Required keys in `kp3_result` for attribution (SPEC-KPE-05) |
| `_COMPLEXITY_REQUIRED_KEYS` | `("syntax_valid", "passed", "violating_functions")` | Required keys in `complexity_result` for attribution (SPEC-KPE-05) |
| `_KP4_REQUIRED_KEYS` | `("passed", "pr_proof_valid", "executable_total", "executable_failed", "errors")` | Required keys in `kp4_result` for attribution (SPEC-KPE-05) |

## 2. Locked Public API (5 Functions)

| # | Function | Signature | Spec | Verified CC / Nesting / Lines | Contract Summary |
| --- | --- | --- | --- | --- | --- |
| 1 | `evaluate_kp2a_skeleton_precheck` | `(cases_doc: Any, stub_results: Any) -> dict[str, Any]` | SPEC-KPE-01 | `6 / 1 / 17` | Extracts cases via `_extract_cases_list(cases_doc, require_function=False)`, indexes `stub_results` via `_index_results_by_case_id`, validates every stub record via `_validate_stub_record`, scans outcomes via `_scan_stub_outcomes`, flags unknown stub case IDs (sorted), enforces `"no_non_raising_cases"` / `"trivial_stub_pass"`, and returns KP2a pre-check result dict. |
| 2 | `grade_kp3_exam` | `(cases_doc: Any, case_results: Any) -> dict[str, Any]` | SPEC-KPE-02 | `6 / 2 / 20` | Extracts cases via `_extract_cases_list(cases_doc, require_function=True)`, indexes `case_results` via `_index_results_by_case_id`, rejects any unknown `case_id` with `ValueError`, grades each case via `_grade_single_kp3_case`, computes `pass_rate = round(passed / total, 4)` and `all_passed = (failed == 0)`, and returns KP3 exam summary dict. |
| 3 | `evaluate_kp4_acceptance` | `(acceptance: Any, exec_results: Any, valid_spec_ids: Any = None) -> dict[str, Any]` | SPEC-KPE-03 | `5 / 1 / 20` | Validates `acceptance` via `validate_acceptance_contract(acceptance, valid_spec_ids=valid_spec_ids)` and indexes `exec_results` via `_index_results_by_case_id`. Fails closed on invalid contract (`errors=list(contract["errors"])`) or zero executable cases (`errors=["no_executable_cases"]`). Delegates `kind == "executable"` filtering & grading to `_grade_executable_cases`, sets `pr_valid = contract["pr_eligible"] and exec_failed == 0`, and returns KP4 gate dict with `failures` entries matching `{"case_id", "spec_id", "reason", "expected", "actual"}`. |
| 4 | `reconcile_complexity` | `(lang: Any, source_code: Any, limits: Any = None) -> dict[str, Any]` | SPEC-KPE-04 | `6 / 2 / 20` | Calls `complexity_core.analyze_code(lang, source_code, limits=limits)`. Catches `ValueError` starting with `"Invalid Python syntax:"` to return a structured `syntax_valid=False` report (with resolved limits via `default_limits`/`check_limits`) instead of crashing; re-raises other errors. On success, extracts `violating_functions` and returns the complexity reconciliation dict. |
| 5 | `attribute_exam_outcome` | `(unit: Any, kp3_result: Any, complexity_result: Any, kp4_result: Any = None, schema_version: Any = DEFAULT_SCHEMA_VERSION) -> dict[str, Any]` | SPEC-KPE-05 | `2 / 1 / 18` | Validates `unit` (`require_non_empty_str`) and required dict keys (`_validate_dict_keys`), classifies `(category, blame_role, next_action)` via `_classify_failure`, builds `FactEnvelope` via `_build_attrib_envelope` (`fact_envelope_core.normalize_envelope`), and returns the attribution dict. |

## 3. Locked Internal Helpers (20 Helpers)

| # | Helper | Signature | Verified CC / Nesting / Lines | Responsibility |
| --- | --- | --- | --- | --- |
| 1 | `_is_non_empty_str` | `(value: Any) -> bool` | `2 / 0 / 2` | Returns `isinstance(value, str) and bool(value.strip())`. |
| 2 | `_require_exact_int` | `(value: Any, field_name: str) -> int` | `2 / 1 / 4` | Raises `TypeError(f"{field_name} must be an int")` if `type(value) is not int` (rejects `bool`, `float`, `str`, `None`), else returns `value`. |
| 3 | `_containers_equal` | `(left: Any, right: Any) -> bool` | `6 / 2 / 8` | Recursively compares two `list`s (length + element-wise `_values_equal`) or two `dict`s (key set equality + value-wise `_values_equal`). |
| 4 | `_values_equal` | `(left: Any, right: Any) -> bool` | `4 / 1 / 6` | Exact type-safe equality: if `bool in (type(left), type(right))`, returns `left is right`; if `type(left) is type(right) and isinstance(left, (list, dict))`, delegates to `_containers_equal`; else returns `bool(left == right)`. |
| 5 | `_validate_case_entry` | `(case: Any, idx: int, seen_ids: set[str], require_function: bool) -> dict[str, Any]` | `5 / 1 / 14` | Validates `case` is `dict`, unique non-empty `"id"`, non-empty `"function"` (when `require_function=True`, else `""`), and `"raises"` is `None` or non-empty string. Returns normalized shallow dict `{"id", "function", "expected", "raises"}`. |
| 6 | `_extract_cases_list` | `(cases_doc: Any, require_function: bool = False) -> list[dict[str, Any]]` | `5 / 1 / 11` | Raises `TypeError` if `not isinstance(cases_doc, dict)`. Raises `ValueError` if `cases_doc.get("cases")` is not a non-empty `list`. Validates all entries via `_validate_case_entry` and returns the normalized list. |
| 7 | `_index_results_by_case_id` | `(results: Any, field_name: str) -> dict[str, dict[str, Any]]` | `5 / 2 / 12` | Raises `TypeError(f"{field_name} must be a list")` if not a `list`. For each entry, validates `isinstance(entry, dict)` and unique non-empty `"case_id"` (`ValueError` on invalid or duplicate), returning `{case_id: entry}`. |
| 8 | `_validate_stub_record` | `(record: dict[str, Any], case_id: str) -> None` | `5 / 1 / 7` | Raises `ValueError` if `record.get("status")` is not a string in `VALID_STUB_STATUSES` or if `record.get("error_type")` is neither `None` nor `str`. |
| 9 | `_is_harness_crash` | `(record: dict[str, Any]) -> bool` | `2 / 0 / 2` | Returns `record["status"] == "harness_error" or record.get("error_type") in HARNESS_CRASH_ERRORS`. |
| 10 | `_scan_stub_outcomes` | `(cases: list[dict[str, Any]], stub_map: dict[str, dict[str, Any]], errors: list[str]) -> tuple[int, int, int]` | `5 / 2 / 17` | Loops over `cases`: accumulates `non_raising_total += int(is_non_raising)`; appends `f"missing_stub_result:{cid}"` if absent; checks `_is_harness_crash(rec)` incrementing `harness_errors` and appending `f"harness_crash:{cid}"`; accumulates `non_raising_passed += int(is_non_raising and rec["status"] == "pass")`. Returns `(non_raising_total, non_raising_passed, harness_errors)`. |
| 11 | `_grade_raising_case` | `(case: dict[str, Any], result: dict[str, Any], actual_raised: str \| None) -> tuple[bool, bool, dict[str, Any] \| None]` | `3 / 1 / 9` | Grades a case expecting exception `expected_exc = case["raises"]`: returns `(True, False, None)` if `actual_raised == expected_exc`; `(False, False, failure("missing_exception"))` if `actual_raised is None`; `(False, True, failure("wrong_exception"))` otherwise. |
| 12 | `_grade_value_case` | `(case: dict[str, Any], result: dict[str, Any], actual_raised: str \| None) -> tuple[bool, bool, dict[str, Any] \| None]` | `3 / 1 / 8` | Grades a non-raising KP3 case: flags non-`None` `actual_raised` as `"runtime_error"` (`is_error=True`); returns `(True, False, None)` if `_values_equal(result.get("actual"), case["expected"])`; else returns `(False, False, failure("value_mismatch"))`. |
| 13 | `_grade_single_kp3_case` | `(case: dict[str, Any], result: dict[str, Any] \| None) -> tuple[bool, bool, dict[str, Any] \| None]` | `5 / 1 / 11` | Handles `result is None` (`"missing_result"`, `is_error=True`), validates `raised` is `None` or non-empty string (`ValueError`), delegates `case["raises"] is not None` to `_grade_raising_case`, else delegates to `_grade_value_case`. |
| 14 | `_check_exec_outcome` | `(case: dict[str, Any], rec: dict[str, Any], cid: str, spec_id: str) -> dict[str, Any] \| None` | `5 / 2 / 11` | For command-based cases, compares `expected_exit_code` (default `0`) vs `rec.get("exit_code", 0)` via `_require_exact_int` (`"exit_code_mismatch"`). Whenever `case.get("expected") is not None`, checks `_values_equal(rec.get("actual"), case["expected"])` (`"output_mismatch"`). Returns `None` on pass, or `{"case_id": cid, "spec_id": spec_id, "reason": str, "expected": Any, "actual": Any}`. |
| 15 | `_grade_single_exec_case` | `(case: dict[str, Any], rec: dict[str, Any] \| None) -> dict[str, Any] \| None` | `5 / 1 / 12` | Extracts trimmed `cid = case["id"].strip()` and `spec_id = case["spec_id"].strip()`. Handles missing record (`"missing_exec_result"`), validates `rec.get("error")` is `None` or `str` (`ValueError`), flags non-empty `error` (`"exec_error"`), else delegates to `_check_exec_outcome`. Every returned failure has exact schema `{"case_id": str, "spec_id": str, "reason": str, "expected": Any, "actual": Any}`. |
| 16 | `_grade_executable_cases` | `(cases: list[dict[str, Any]], res_map: dict[str, dict[str, Any]]) -> tuple[int, int, list[dict[str, Any]]]` | `5 / 2 / 11` | Filters `exec_cases = [c for c in cases if c["kind"] == "executable"]`, grades each via `_grade_single_exec_case(case, res_map.get(case["id"].strip()))`, collects non-`None` failure records (`{"case_id", "spec_id", "reason", "expected", "actual"}`), and returns `(len(exec_cases), len(exec_cases) - len(failures), failures)`. |
| 17 | `_validate_dict_keys` | `(data: Any, name: str, required_keys: tuple[str, ...]) -> None` | `4 / 2 / 6` | Raises `TypeError(f"{name} must be a dict")` if not a `dict`; raises `ValueError(f"{name} missing required key: {key!r}")` for the first missing key. |
| 18 | `_classify_kp4_failure` | `(kp4_result: dict[str, Any]) -> tuple[str, str, str]` | `5 / 1 / 8` | Evaluates KP4 failure priority: zero executable cases or `"no_executable_cases"` -> `("missing_executable_proof", "architect", "add_executable_acceptance_cases_before_pr")`; non-empty `errors` -> `("acceptance_failure", "maintainer", "repair_acceptance_contract_and_rerun_kp4")`; `not pr_proof_valid` -> `("acceptance_failure", "code_builder", "fix_executable_acceptance_failures_and_rerun_kp4")`; else `("pass", "none", "proceed_to_next_gate")`. |
| 19 | `_classify_failure` | `(kp3_result: dict[str, Any], complexity_result: dict[str, Any], kp4_result: dict[str, Any] \| None) -> tuple[str, str, str]` | `6 / 1 / 12` | Enforces deterministic attribution cascade: `syntax_or_runtime` -> `logic_mismatch` -> `complexity_violation` -> `_classify_kp4_failure` (when `kp4_result is not None`) -> `pass`. |
| 20 | `_build_attrib_envelope` | `(unit: str, category: str, blame_role: str, next_action: str, kp3_result: dict[str, Any], complexity_result: dict[str, Any], kp4_result: dict[str, Any] \| None, schema_version: str) -> dict[str, Any]` | `5 / 1 / 21` | Builds `checked_scope`, `unchecked_scope`, and `findings` (`[]` on `"pass"`, else 1 rule-confirmed finding with structured `evidence`), and returns `normalize_envelope(ENVELOPE_SOURCE, schema_version, checked_scope, unchecked_scope, findings)`. |

## 4. Exact Return Schemas

### `evaluate_kp2a_skeleton_precheck`
```json
{
  "passed": true,
  "total_cases": 4,
  "non_raising_total": 3,
  "non_raising_passed": 0,
  "harness_error_count": 0,
  "errors": []
}
```

### `grade_kp3_exam`
```json
{
  "passed": 3,
  "failed": 1,
  "error_count": 0,
  "total": 4,
  "pass_rate": 0.75,
  "all_passed": false,
  "failures": [
    {
      "case_id": "DEMO-004",
      "function": "compute",
      "reason": "value_mismatch",
      "expected": 42,
      "actual": 41
    }
  ]
}
```

### `evaluate_kp4_acceptance`
```json
{
  "passed": false,
  "pr_proof_valid": false,
  "executable_total": 2,
  "executable_passed": 1,
  "executable_failed": 1,
  "paper_ignored": 1,
  "failures": [
    {
      "case_id": "ACC-1",
      "spec_id": "SPEC-DM-01",
      "reason": "exit_code_mismatch",
      "expected": 0,
      "actual": 1
    }
  ],
  "errors": [],
  "contract": { "...": "kp_prep_design_core.validate_acceptance_contract output" }
}
```
Each item in `failures` has exact keys `{"case_id": str, "spec_id": str, "reason": str, "expected": Any, "actual": Any}` (with trimmed `case_id` and `spec_id`).

### `reconcile_complexity`
```json
{
  "lang": "python",
  "syntax_valid": true,
  "passed": true,
  "syntax_error": "",
  "limits": {"max_cc": 6, "max_nesting": 3, "max_lines": 25},
  "total_functions": 2,
  "violating_functions": [],
  "report": { "...": "complexity_core.analyze_code output" }
}
```

### `attribute_exam_outcome`
```json
{
  "unit": "demo_core",
  "passed": false,
  "category": "logic_mismatch",
  "blame_role": "code_builder",
  "next_action": "fix_logic_mismatch_and_rerun_kp3",
  "envelope": {
    "source": "kp_exam_attrib_core",
    "schema_version": "1.0.0",
    "checked_scope": ["complexity", "kp3_exam"],
    "unchecked_scope": [{"item": "kp4_acceptance", "reason": "not_provided"}],
    "findings": [
      {
        "id": "<16-hex-sha256>",
        "logical_id": "demo_core:logic_mismatch",
        "summary": "demo_core failed attribution with logic_mismatch (blame: code_builder)",
        "evidence": {
          "unit": "demo_core",
          "category": "logic_mismatch",
          "blame_role": "code_builder",
          "next_action": "fix_logic_mismatch_and_rerun_kp3",
          "kp3_failed": 1,
          "kp3_error_count": 0,
          "complexity_violations": 0,
          "kp4_failed": 0
        },
        "confirmed_by": "rule",
        "confidence": "high",
        "status": "confirmed"
      }
    ]
  }
}
```

## 5. Exact Error & String Templates

- **Error Types**:
  - `TypeError`: non-`dict` `cases_doc`, `acceptance`, `kp3_result`, `complexity_result`, or non-`dict`/non-`None` `kp4_result`; non-`list` `stub_results`, `case_results`, or `exec_results`; non-exact `int` (including `bool`) `exit_code` or `expected_exit_code`; plus `TypeError` propagated from `complexity_core.analyze_code` or `kp_prep_design_core.validate_acceptance_contract`.
  - `ValueError`: empty/non-`list` `cases`; non-`dict` or duplicate/empty `id`/`case_id`; invalid `status`/`error_type`/`raised`/`error`; unknown `case_id` in `case_results`; missing required keys in `kp3_result`/`complexity_result`/`kp4_result`; empty/non-`str` `unit`; invalid `schema_version`; plus non-syntax `ValueError` propagated from `complexity_core.analyze_code`.
- **KP2a Error Tags**: `"missing_stub_result:<case_id>"`, `"harness_crash:<case_id>"`, `"unknown_stub_result:<case_id>"`, `"no_non_raising_cases"`, `"trivial_stub_pass"`.
- **KP3 Failure Reasons**: `"missing_result"`, `"missing_exception"`, `"wrong_exception"`, `"runtime_error"`, `"value_mismatch"`.
- **KP4 Failure Reasons & Errors**: `"missing_exec_result"`, `"exec_error"`, `"exit_code_mismatch"`, `"output_mismatch"`, `"no_executable_cases"`.
- **Attribution `next_action` Values**:
  - `"proceed_to_next_gate"`
  - `"fix_syntax_or_runtime_error_and_rerun_kp3"`
  - `"fix_logic_mismatch_and_rerun_kp3"`
  - `"refactor_functions_within_complexity_budget"`
  - `"add_executable_acceptance_cases_before_pr"`
  - `"repair_acceptance_contract_and_rerun_kp4"`
  - `"fix_executable_acceptance_failures_and_rerun_kp4"`
- **Finding Summary Template**: `f"{clean_unit} failed attribution with {category} (blame: {blame_role})"`
- **Finding Logical ID Template**: `f"{clean_unit}:{category}"`

## 6. Complexity Budget Verification

- Verified against `complexity_core.analyze_code("python", ...)` across all **25 functions** (5 public + 20 helpers):
  - Maximum function CC: **6** (`<= 6` ceiling; `evaluate_kp4_acceptance` = 5, `_grade_single_kp3_case` = 5, `_scan_stub_outcomes` = 5)
  - Maximum nesting depth: **2** (`<= 3` ceiling)
  - Maximum non-empty lines per function: **21** (`<= 25` ceiling)
- Zero I/O, zero global mutable state, 100% deterministic JSON-native return types.
