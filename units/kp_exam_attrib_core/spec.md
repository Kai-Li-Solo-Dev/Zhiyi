# Unit Spec: `kp_exam_attrib_core`

- **Unit**: `kp_exam_attrib_core` (Layer 2 — Workflow Core, `#13` in DAG)
- **Language**: Python 3.11+ (stdlib only, zero file/network/subprocess/env I/O)
- **Direct Dependencies**:
  - `zhiyi/core/fact_envelope_core.py` (`require_non_empty_str`, `normalize_envelope`)
  - `zhiyi/core/complexity_core.py` (`analyze_code`, `default_limits`, `check_limits`)
  - `zhiyi/core/kp_prep_design_core.py` (`validate_acceptance_contract`)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal

Provide pure, deterministic, zero-I/O primitives for KP2a skeleton pre-check gating, KP3 blind-builder exam grading, KP4 `acceptance.json` `executable` execution grading, complexity reconciliation, and deterministic failure attribution emitted as a `FactEnvelope`:
1. **KP2a Skeleton Pre-Check Gate**: verify fail-closed that `cases.json` run against an empty/stub skeleton actually catches stub behavior (no 100% false-positive pass on non-raising cases, no harness syntax/import crash, no missing or unknown stub result records).
2. **KP3 Blind Builder Exam Grader**: compare recorded case execution outputs against `cases.json` expected outcomes (using type-safe equality that distinguishes `bool` from `int`), computing exact `passed`, `failed`, `error_count`, `pass_rate`, and per-case failure records.
3. **KP4 `acceptance.json` `executable` Gate**: validate the acceptance contract via `kp_prep_design_core.validate_acceptance_contract`, enforce fail-closed that ONLY `executable` cases count as PR execution proof (`paper` cases NEVER count as executable proof), and grade recorded sandbox execution outputs against each `executable` case.
4. **Complexity Reconciliation & Deterministic Failure Attribution**: run `complexity_core.analyze_code(lang, source_code, limits=limits)` to verify complexity compliance (`CC`, `nesting`, `lines`) while safely surfacing Python syntax errors, then combine KP3 + complexity + optional KP4 outcomes into a deterministic attribution (`category`, `blame_role`, `next_action`) wrapped in a `FactEnvelope` via `fact_envelope_core.normalize_envelope`.

## Numbered Requirements

- **SPEC-KPE-01 (KP2a Skeleton Pre-Check Gate — Fail-Closed Stub Verification)**:
  - `evaluate_kp2a_skeleton_precheck(cases_doc, stub_results)` MUST reject non-`dict` `cases_doc` with `TypeError`, non-`list` `stub_results` with `TypeError`, and missing/empty/malformed `cases` or malformed/duplicate `stub_results` records with `ValueError`.
  - Each `cases_doc["cases"]` entry MUST be a `dict` with a unique non-empty string `"id"` and `"raises"` equal to `None` or a non-empty string.
  - Each `stub_results` entry MUST be a `dict` with:
    - `"case_id"`: unique non-empty string (`ValueError` if invalid or duplicated).
    - `"status"`: string in `VALID_STUB_STATUSES = {"pass", "fail", "error", "harness_error"}` (`ValueError` otherwise).
    - `"error_type"`: optional `None` or `str` (`ValueError` otherwise).
  - Evaluates fail-closed checks and collects deterministic `errors: list[str]`:
    1. Any declared case missing from `stub_results` -> appends `f"missing_stub_result:{case_id}"`.
    2. Any stub result with `status == "harness_error"` OR `error_type in HARNESS_CRASH_ERRORS` (`{"SyntaxError", "ImportError", "ModuleNotFoundError", "IndentationError"}`) -> increments `harness_error_count` and appends `f"harness_crash:{case_id}"`.
    3. Any `case_id` present in `stub_results` but absent from `cases_doc["cases"]` (iterated in sorted order) -> appends `f"unknown_stub_result:{case_id}"`.
    4. Counts `non_raising_total` (cases with `raises is None`) and `non_raising_passed` (non-raising cases whose stub result has `status == "pass"`):
       - If `non_raising_total == 0` -> appends `"no_non_raising_cases"`.
       - Else if `non_raising_passed == non_raising_total` (100% false-positive pass on a stub) -> appends `"trivial_stub_pass"`.
  - Sets `passed = (not errors)` and returns `{"passed": bool, "total_cases": int, "non_raising_total": int, "non_raising_passed": int, "harness_error_count": int, "errors": list[str]}`.

- **SPEC-KPE-02 (KP3 Blind Builder Exam Grader)**:
  - `grade_kp3_exam(cases_doc, case_results)` MUST reject non-`dict` `cases_doc` with `TypeError`, non-`list` `case_results` with `TypeError`, and missing/empty/malformed `cases` (each requiring unique non-empty `"id"`, non-empty `"function"`, and `None` or non-empty string `"raises"`) or malformed/duplicate/unknown `case_results` with `ValueError`.
  - Each `case_results` entry MUST be a `dict` with unique non-empty `"case_id"` belonging to `cases_doc["cases"]`, optional `"actual"` (defaults to `None`), and optional `"raised"` (`None` or non-empty string; invalid non-`None` non-string or blank string raises `ValueError`).
  - Grades each case in `cases_doc["cases"]` order:
    - Missing result for a declared `case_id` -> `failed += 1`, `error_count += 1`, failure record `{"case_id": cid, "function": fn, "reason": "missing_result", "expected": expected_or_raises, "actual": None}`.
    - When `case["raises"]` is a non-empty string `expected_exc`:
      - `actual_raised == expected_exc` -> `passed += 1`.
      - `actual_raised is None` -> `failed += 1`, failure record with `reason="missing_exception"`, `expected=expected_exc`, `actual=result.get("actual")`.
      - `actual_raised != expected_exc` -> `failed += 1`, `error_count += 1`, failure record with `reason="wrong_exception"`, `expected=expected_exc`, `actual=actual_raised`.
    - When `case["raises"] is None`:
      - `actual_raised is not None` -> `failed += 1`, `error_count += 1`, failure record with `reason="runtime_error"`, `expected=case.get("expected")`, `actual=actual_raised`.
      - Exact type-safe equality (`bool` never equals `int`, recursively applied to nested `list` and `dict` values): match -> `passed += 1`; mismatch -> `failed += 1`, failure record with `reason="value_mismatch"`, `expected=case.get("expected")`, `actual=result.get("actual")`.
  - Computes `total = len(cases)`, `pass_rate = round(passed / total, 4)`, `all_passed = (failed == 0)`.
  - Returns `{"passed": int, "failed": int, "error_count": int, "total": int, "pass_rate": float, "all_passed": bool, "failures": list[dict[str, Any]]}`.

- **SPEC-KPE-03 (KP4 `acceptance.json` `executable` Gate & Paper-Only Rejection)**:
  - `evaluate_kp4_acceptance(acceptance, exec_results, valid_spec_ids=None)` MUST validate `acceptance` via `kp_prep_design_core.validate_acceptance_contract(acceptance, valid_spec_ids=valid_spec_ids)` and validate `exec_results` is a `list` (`TypeError` otherwise) of unique-`case_id` dicts (`ValueError` otherwise).
  - Fail-closed contract enforcement:
    - If `not contract["valid"]`: returns `passed=False`, `pr_proof_valid=False`, `executable_total=contract["executable_count"]`, `executable_passed=0`, `executable_failed=0`, `paper_ignored=contract["paper_count"]`, `failures=[]`, `errors=list(contract["errors"])`, `contract=contract`.
    - If `not contract["has_executable_coverage"]` (including `paper_only == True`): `paper` cases NEVER count as executable PR proof; returns `passed=False`, `pr_proof_valid=False`, `executable_total=0`, `executable_passed=0`, `executable_failed=0`, `paper_ignored=contract["paper_count"]`, `failures=[]`, `errors=["no_executable_cases"]`, `contract=contract`.
  - Grades ONLY `acceptance["cases"]` entries with `kind == "executable"` (ignoring all `"paper"` cases, counted in `paper_ignored`). Every entry appended to `failures` MUST have the exact schema `{"case_id": str, "spec_id": str, "reason": str, "expected": Any, "actual": Any}` (with trimmed `case_id` and `spec_id`):
    - Missing `exec_results` entry -> `{"case_id": cid, "spec_id": spec_id, "reason": "missing_exec_result", "expected": case.get("expected"), "actual": None}`.
    - Non-empty string `rec.get("error")` (non-`None`, non-`str` raises `ValueError`) -> `{"case_id": cid, "spec_id": spec_id, "reason": "exec_error", "expected": case.get("expected"), "actual": rec["error"].strip()}`.
    - Command-based case (`case.get("command")` is non-empty string): validates `expected_exit_code` (default `0`) and `rec.get("exit_code", 0)` as exact `int`s (`TypeError` otherwise); mismatch -> `{"case_id": cid, "spec_id": spec_id, "reason": "exit_code_mismatch", "expected": exp_exit, "actual": act_exit}`.
    - Output check: whenever `case.get("expected") is not None`, compares `rec.get("actual")` against `case["expected"]` via type-safe equality; mismatch -> `{"case_id": cid, "spec_id": spec_id, "reason": "output_mismatch", "expected": case["expected"], "actual": rec.get("actual")}`.
  - Sets `pr_proof_valid = (contract["pr_eligible"] and executable_failed == 0)` and `passed = pr_proof_valid`.
  - Returns `{"passed": bool, "pr_proof_valid": bool, "executable_total": int, "executable_passed": int, "executable_failed": int, "paper_ignored": int, "failures": list[dict[str, Any]], "errors": list[str], "contract": dict[str, Any]}`.

- **SPEC-KPE-04 (Complexity Reconciliation via `complexity_core.analyze_code`)**:
  - `reconcile_complexity(lang, source_code, limits=None)` delegates directly to `complexity_core.analyze_code(lang, source_code, limits=limits)`.
  - Invalid `lang`, non-`str` `source_code`, or invalid `limits` propagate `TypeError`/`ValueError` directly from `complexity_core`.
  - When `analyze_code` raises `ValueError` starting with `"Invalid Python syntax:"`, catches it and returns a structured syntax-failure report without crashing:
    `{"lang": "python", "syntax_valid": False, "passed": False, "syntax_error": str(exc), "limits": effective_limits, "total_functions": 0, "violating_functions": [], "report": None}`.
  - When `analyze_code` succeeds, extracts `violating_functions` as `[{"name", "cc", "nesting", "lines", "violations"}]` for each function with `not fn["passed"]` and returns:
    `{"lang": report["lang"], "syntax_valid": True, "passed": report["passed"], "syntax_error": "", "limits": report["limits"], "total_functions": len(report["functions"]), "violating_functions": violating_functions, "report": report}`.

- **SPEC-KPE-05 (Deterministic Failure Attribution & `FactEnvelope` Emission)**:
  - `attribute_exam_outcome(unit, kp3_result, complexity_result, kp4_result=None, schema_version="1.0.0")` validates:
    - `unit`: non-empty string via `fact_envelope_core.require_non_empty_str(unit, "unit")` (`ValueError` otherwise).
    - `kp3_result`: `dict` (`TypeError`) containing required keys `("all_passed", "passed", "failed", "error_count", "failures")` (`ValueError` if missing).
    - `complexity_result`: `dict` (`TypeError`) containing required keys `("syntax_valid", "passed", "violating_functions")` (`ValueError` if missing).
    - `kp4_result`: `None` or `dict` (`TypeError`) containing required keys `("passed", "pr_proof_valid", "executable_total", "executable_failed", "errors")` (`ValueError` if missing).
  - Applies strict deterministic priority order for `(category, blame_role, next_action)`:
    1. `not complexity_result["syntax_valid"] or kp3_result["error_count"] > 0` -> `("syntax_or_runtime", "code_builder", "fix_syntax_or_runtime_error_and_rerun_kp3")`
    2. `not kp3_result["all_passed"]` -> `("logic_mismatch", "code_builder", "fix_logic_mismatch_and_rerun_kp3")`
    3. `not complexity_result["passed"]` -> `("complexity_violation", "code_builder", "refactor_functions_within_complexity_budget")`
    4. When `kp4_result is not None` and (`kp4_result["executable_total"] == 0` or `"no_executable_cases"` in `kp4_result["errors"]`) -> `("missing_executable_proof", "architect", "add_executable_acceptance_cases_before_pr")`
    5. When `kp4_result is not None` and `kp4_result["errors"]` is non-empty -> `("acceptance_failure", "maintainer", "repair_acceptance_contract_and_rerun_kp4")`
    6. When `kp4_result is not None` and `not kp4_result["pr_proof_valid"]` -> `("acceptance_failure", "code_builder", "fix_executable_acceptance_failures_and_rerun_kp4")`
    7. Otherwise -> `("pass", "none", "proceed_to_next_gate")`
  - Wraps the outcome into a `FactEnvelope` via `fact_envelope_core.normalize_envelope`:
    - `source = "kp_exam_attrib_core"`
    - `schema_version = schema_version`
    - `checked_scope = ["kp3_exam", "complexity"] + (["kp4_acceptance"] if kp4_result is not None else [])` (sorted by `normalize_envelope`)
    - `unchecked_scope = [{"item": "kp4_acceptance", "reason": "not_provided"}]` when `kp4_result is None` else `[]`
    - `findings`: `[]` when `category == "pass"`, else one rule-confirmed finding:
      - `logical_id`: `f"{clean_unit}:{category}"`
      - `summary`: `f"{clean_unit} failed attribution with {category} (blame: {blame_role})"`
      - `evidence`: `{"unit": clean_unit, "category": category, "blame_role": blame_role, "next_action": next_action, "kp3_failed": kp3_result["failed"], "kp3_error_count": kp3_result["error_count"], "complexity_violations": len(complexity_result["violating_functions"]), "kp4_failed": 0 if kp4_result is None else kp4_result["executable_failed"]}`
      - `confirmed_by`: `"rule"`, `status`: `"confirmed"`
  - Returns `{"unit": clean_unit, "passed": category == "pass", "category": category, "blame_role": blame_role, "next_action": next_action, "envelope": envelope}`.

- **SPEC-KPE-06 (Determinism, Immutability, & Zero I/O)**:
  - Pure Python stdlib (`typing.Any`) plus direct dependencies (`fact_envelope_core`, `complexity_core`, `kp_prep_design_core`) only.
  - Zero filesystem, network, subprocess, environment, or wall-clock I/O; no mutation of caller-supplied objects; no mutable module-level state.

## Boundaries & Non-Goals

- Does NOT execute Python code, pytest, or shell commands in a subprocess or sandbox (consumes recorded execution outputs produced by the Layer-3 runner/sandbox).
- Does NOT read `cases.json`, `acceptance.json`, or source files from disk.
- Does NOT modify source code, retry builder calls, or emit CLI output.
