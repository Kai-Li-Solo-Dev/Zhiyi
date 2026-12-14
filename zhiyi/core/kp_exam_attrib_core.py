"""Pure, deterministic KP2a/KP3/KP4 exam grading & attribution core (Layer 2)."""

from typing import Any

from zhiyi.core.complexity_core import analyze_code, check_limits, default_limits
from zhiyi.core.fact_envelope_core import normalize_envelope, require_non_empty_str
from zhiyi.core.kp_prep_design_core import validate_acceptance_contract

ENVELOPE_SOURCE: str = "kp_exam_attrib_core"
DEFAULT_SCHEMA_VERSION: str = "1.0.0"
VALID_STUB_STATUSES: frozenset[str] = frozenset(
    {"pass", "fail", "error", "harness_error"}
)
HARNESS_CRASH_ERRORS: frozenset[str] = frozenset(
    {"SyntaxError", "ImportError", "ModuleNotFoundError", "IndentationError"}
)
ATTRIBUTION_CATEGORIES: frozenset[str] = frozenset(
    {
        "pass",
        "syntax_or_runtime",
        "logic_mismatch",
        "complexity_violation",
        "acceptance_failure",
        "missing_executable_proof",
    }
)
BLAME_ROLES: frozenset[str] = frozenset(
    {"none", "code_builder", "architect", "maintainer"}
)
_KP3_REQUIRED_KEYS: tuple[str, ...] = (
    "all_passed",
    "passed",
    "failed",
    "error_count",
    "failures",
)
_COMPLEXITY_REQUIRED_KEYS: tuple[str, ...] = (
    "syntax_valid",
    "passed",
    "violating_functions",
)
_KP4_REQUIRED_KEYS: tuple[str, ...] = (
    "passed",
    "pr_proof_valid",
    "executable_total",
    "executable_failed",
    "errors",
)


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _require_exact_int(value: Any, field_name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{field_name} must be an int")
    return value


def _containers_equal(left: Any, right: Any) -> bool:
    if isinstance(left, list):
        return len(left) == len(right) and all(
            _values_equal(a, b) for a, b in zip(left, right)
        )
    if set(left.keys()) != set(right.keys()):
        return False
    return all(_values_equal(left[k], right[k]) for k in left)


def _values_equal(left: Any, right: Any) -> bool:
    if bool in (type(left), type(right)):
        return left is right
    if type(left) is type(right) and isinstance(left, (list, dict)):
        return _containers_equal(left, right)
    return bool(left == right)


def _validate_case_entry(
    case: Any, idx: int, seen_ids: set[str], require_function: bool
) -> dict[str, Any]:
    if not isinstance(case, dict):
        raise ValueError(f"case[{idx}] must be a dict")
    cid = require_non_empty_str(case.get("id"), f"case[{idx}].id")
    if cid in seen_ids:
        raise ValueError(f"duplicate case id: {cid!r}")
    seen_ids.add(cid)
    fn = (
        require_non_empty_str(case.get("function"), f"case[{idx}].function")
        if require_function
        else ""
    )
    raises = case.get("raises")
    if raises is not None:
        raises = require_non_empty_str(raises, f"case[{idx}].raises")
    return {"id": cid, "function": fn, "expected": case.get("expected"), "raises": raises}


def _extract_cases_list(
    cases_doc: Any, require_function: bool = False
) -> list[dict[str, Any]]:
    if not isinstance(cases_doc, dict):
        raise TypeError("cases_doc must be a dict")
    raw_cases = cases_doc.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("cases_doc.cases must be a non-empty list")
    seen_ids: set[str] = set()
    return [
        _validate_case_entry(case, idx, seen_ids, require_function)
        for idx, case in enumerate(raw_cases)
    ]


def _index_results_by_case_id(
    results: Any, field_name: str
) -> dict[str, dict[str, Any]]:
    if not isinstance(results, list):
        raise TypeError(f"{field_name} must be a list")
    indexed: dict[str, dict[str, Any]] = {}
    for idx, entry in enumerate(results):
        if not isinstance(entry, dict):
            raise ValueError(f"{field_name}[{idx}] must be a dict")
        cid = require_non_empty_str(entry.get("case_id"), f"{field_name}[{idx}].case_id")
        if cid in indexed:
            raise ValueError(f"duplicate case_id in {field_name}: {cid!r}")
        indexed[cid] = entry
    return indexed


def _validate_stub_record(record: dict[str, Any], case_id: str) -> None:
    status = record.get("status")
    if not isinstance(status, str) or status not in VALID_STUB_STATUSES:
        raise ValueError(f"invalid stub status for {case_id!r}: {status!r}")
    error_type = record.get("error_type")
    if error_type is not None and not isinstance(error_type, str):
        raise ValueError(f"invalid error_type for {case_id!r}: {error_type!r}")


def _is_harness_crash(record: dict[str, Any]) -> bool:
    return (
        record["status"] == "harness_error"
        or record.get("error_type") in HARNESS_CRASH_ERRORS
    )


def _scan_stub_outcomes(
    cases: list[dict[str, Any]], stub_map: dict[str, dict[str, Any]], errors: list[str]
) -> tuple[int, int, int]:
    non_raising_total, non_raising_passed, harness_errors = 0, 0, 0
    for case in cases:
        cid = case["id"]
        is_non_raising = case["raises"] is None
        non_raising_total += int(is_non_raising)
        rec = stub_map.get(cid)
        if rec is None:
            errors.append(f"missing_stub_result:{cid}")
            continue
        if _is_harness_crash(rec):
            harness_errors += 1
            errors.append(f"harness_crash:{cid}")
        non_raising_passed += int(is_non_raising and rec["status"] == "pass")
    return (non_raising_total, non_raising_passed, harness_errors)


def _grade_raising_case(
    case: dict[str, Any], result: dict[str, Any], actual_raised: str | None
) -> tuple[bool, bool, dict[str, Any] | None]:
    expected_exc = case["raises"]
    if actual_raised == expected_exc:
        return (True, False, None)
    if actual_raised is None:
        reason, actual, is_err = "missing_exception", result.get("actual"), False
    else:
        reason, actual, is_err = "wrong_exception", actual_raised, True
    failure = {
        "case_id": case["id"], "function": case["function"],
        "reason": reason, "expected": expected_exc, "actual": actual,
    }
    return (False, is_err, failure)


def _grade_value_case(
    case: dict[str, Any], result: dict[str, Any], actual_raised: str | None
) -> tuple[bool, bool, dict[str, Any] | None]:
    if actual_raised is not None:
        failure = {
            "case_id": case["id"], "function": case["function"],
            "reason": "runtime_error", "expected": case["expected"],
            "actual": actual_raised,
        }
        return (False, True, failure)
    actual = result.get("actual")
    if _values_equal(actual, case["expected"]):
        return (True, False, None)
    failure = {
        "case_id": case["id"], "function": case["function"],
        "reason": "value_mismatch", "expected": case["expected"], "actual": actual,
    }
    return (False, False, failure)


def _grade_single_kp3_case(
    case: dict[str, Any], result: dict[str, Any] | None
) -> tuple[bool, bool, dict[str, Any] | None]:
    if result is None:
        expected = case["raises"] if case["raises"] is not None else case["expected"]
        failure = {
            "case_id": case["id"], "function": case["function"],
            "reason": "missing_result", "expected": expected, "actual": None,
        }
        return (False, True, failure)
    raw_raised = result.get("raised")
    actual_raised = (
        require_non_empty_str(raw_raised, f"result[{case['id']}].raised")
        if raw_raised is not None
        else None
    )
    if case["raises"] is not None:
        return _grade_raising_case(case, result, actual_raised)
    return _grade_value_case(case, result, actual_raised)


def _check_exec_outcome(
    case: dict[str, Any], rec: dict[str, Any], cid: str, spec_id: str
) -> dict[str, Any] | None:
    if _is_non_empty_str(case.get("command")):
        exp_code = _require_exact_int(case.get("expected_exit_code", 0), "expected_exit_code")
        act_code = _require_exact_int(rec.get("exit_code", 0), "exit_code")
        if act_code != exp_code:
            return {
                "case_id": cid, "spec_id": spec_id, "reason": "exit_code_mismatch",
                "expected": exp_code, "actual": act_code,
            }
    if case.get("expected") is not None and not _values_equal(rec.get("actual"), case["expected"]):
        return {
            "case_id": cid, "spec_id": spec_id, "reason": "output_mismatch",
            "expected": case["expected"], "actual": rec.get("actual"),
        }
    return None


def _grade_single_exec_case(
    case: dict[str, Any], rec: dict[str, Any] | None
) -> dict[str, Any] | None:
    cid, spec_id = case["id"].strip(), case["spec_id"].strip()
    if rec is None:
        return {
            "case_id": cid, "spec_id": spec_id, "reason": "missing_exec_result",
            "expected": case.get("expected"), "actual": None,
        }
    err = rec.get("error")
    if err is not None and not isinstance(err, str):
        raise ValueError(f"invalid error for {cid!r}: {err!r}")
    if _is_non_empty_str(err):
        return {
            "case_id": cid, "spec_id": spec_id, "reason": "exec_error",
            "expected": case.get("expected"), "actual": err.strip(),
        }
    return _check_exec_outcome(case, rec, cid, spec_id)


def _grade_executable_cases(
    cases: list[dict[str, Any]], res_map: dict[str, dict[str, Any]]
) -> tuple[int, int, list[dict[str, Any]]]:
    exec_cases = [c for c in cases if c["kind"] == "executable"]
    failures: list[dict[str, Any]] = []
    for case in exec_cases:
        failure = _grade_single_exec_case(case, res_map.get(case["id"].strip()))
        if failure is not None:
            failures.append(failure)
    exec_total = len(exec_cases)
    return (exec_total, exec_total - len(failures), failures)


def _validate_dict_keys(
    data: Any, name: str, required_keys: tuple[str, ...]
) -> None:
    if not isinstance(data, dict):
        raise TypeError(f"{name} must be a dict")
    for key in required_keys:
        if key not in data:
            raise ValueError(f"{name} missing required key: {key!r}")


def _classify_kp4_failure(kp4_result: dict[str, Any]) -> tuple[str, str, str]:
    errors = kp4_result["errors"]
    if kp4_result["executable_total"] == 0 or "no_executable_cases" in errors:
        return (
            "missing_executable_proof", "architect",
            "add_executable_acceptance_cases_before_pr",
        )
    if errors:
        return ("acceptance_failure", "maintainer", "repair_acceptance_contract_and_rerun_kp4")
    if not kp4_result["pr_proof_valid"]:
        return (
            "acceptance_failure", "code_builder",
            "fix_executable_acceptance_failures_and_rerun_kp4",
        )
    return ("pass", "none", "proceed_to_next_gate")


def _classify_failure(
    kp3_result: dict[str, Any], complexity_result: dict[str, Any], kp4_result: dict[str, Any] | None
) -> tuple[str, str, str]:
    if not complexity_result["syntax_valid"] or kp3_result["error_count"] > 0:
        return ("syntax_or_runtime", "code_builder", "fix_syntax_or_runtime_error_and_rerun_kp3")
    if not kp3_result["all_passed"]:
        return ("logic_mismatch", "code_builder", "fix_logic_mismatch_and_rerun_kp3")
    if not complexity_result["passed"]:
        return ("complexity_violation", "code_builder", "refactor_functions_within_complexity_budget")
    if kp4_result is not None:
        return _classify_kp4_failure(kp4_result)
    return ("pass", "none", "proceed_to_next_gate")


def _build_attrib_envelope(
    unit: str, category: str, blame_role: str, next_action: str,
    kp3_result: dict[str, Any], complexity_result: dict[str, Any],
    kp4_result: dict[str, Any] | None, schema_version: str,
) -> dict[str, Any]:
    if kp4_result is None:
        checked_scope, kp4_failed = ["kp3_exam", "complexity"], 0
        unchecked_scope = [{"item": "kp4_acceptance", "reason": "not_provided"}]
    else:
        checked_scope = ["kp3_exam", "complexity", "kp4_acceptance"]
        unchecked_scope, kp4_failed = [], kp4_result["executable_failed"]
    findings: list[dict[str, Any]] = []
    if category != "pass":
        evidence = {
            "unit": unit, "category": category, "blame_role": blame_role, "next_action": next_action,
            "kp3_failed": kp3_result["failed"], "kp3_error_count": kp3_result["error_count"],
            "complexity_violations": len(complexity_result["violating_functions"]), "kp4_failed": kp4_failed,
        }
        findings.append({
            "logical_id": f"{unit}:{category}",
            "summary": f"{unit} failed attribution with {category} (blame: {blame_role})",
            "evidence": evidence, "confirmed_by": "rule", "status": "confirmed",
        })
    return normalize_envelope(ENVELOPE_SOURCE, schema_version, checked_scope, unchecked_scope, findings)


def evaluate_kp2a_skeleton_precheck(cases_doc: Any, stub_results: Any) -> dict[str, Any]:
    cases = _extract_cases_list(cases_doc, require_function=False)
    stub_map = _index_results_by_case_id(stub_results, "stub_results")
    for cid, rec in stub_map.items():
        _validate_stub_record(rec, cid)
    errors: list[str] = []
    non_raising_total, non_raising_passed, harness_errors = _scan_stub_outcomes(
        cases, stub_map, errors
    )
    known_ids = {case["id"] for case in cases}
    errors.extend(f"unknown_stub_result:{cid}" for cid in sorted(stub_map.keys() - known_ids))
    if non_raising_total == 0:
        errors.append("no_non_raising_cases")
    elif non_raising_passed == non_raising_total:
        errors.append("trivial_stub_pass")
    return {
        "passed": not errors, "total_cases": len(cases),
        "non_raising_total": non_raising_total, "non_raising_passed": non_raising_passed,
        "harness_error_count": harness_errors, "errors": errors,
    }


def grade_kp3_exam(cases_doc: Any, case_results: Any) -> dict[str, Any]:
    cases = _extract_cases_list(cases_doc, require_function=True)
    res_map = _index_results_by_case_id(case_results, "case_results")
    known_ids = {case["id"] for case in cases}
    unknown = sorted(res_map.keys() - known_ids)
    if unknown:
        raise ValueError(f"unknown case_id in case_results: {unknown[0]!r}")
    passed, error_count, failures = 0, 0, []
    for case in cases:
        ok, is_err, failure = _grade_single_kp3_case(case, res_map.get(case["id"]))
        passed += int(ok)
        error_count += int(is_err)
        if failure is not None:
            failures.append(failure)
    total = len(cases)
    failed = total - passed
    return {
        "passed": passed, "failed": failed, "error_count": error_count,
        "total": total, "pass_rate": round(passed / total, 4),
        "all_passed": failed == 0, "failures": failures,
    }


def evaluate_kp4_acceptance(
    acceptance: Any, exec_results: Any, valid_spec_ids: Any = None
) -> dict[str, Any]:
    contract = validate_acceptance_contract(acceptance, valid_spec_ids=valid_spec_ids)
    res_map = _index_results_by_case_id(exec_results, "exec_results")
    if not contract["valid"] or contract["executable_count"] == 0:
        errors = list(contract["errors"]) if not contract["valid"] else ["no_executable_cases"]
        return {
            "passed": False, "pr_proof_valid": False,
            "executable_total": contract["executable_count"],
            "executable_passed": 0, "executable_failed": 0,
            "paper_ignored": contract["paper_count"],
            "failures": [], "errors": errors, "contract": contract,
        }
    exec_total, exec_passed, failures = _grade_executable_cases(acceptance["cases"], res_map)
    exec_failed = exec_total - exec_passed
    pr_valid = contract["pr_eligible"] and exec_failed == 0
    return {
        "passed": pr_valid, "pr_proof_valid": pr_valid,
        "executable_total": exec_total, "executable_passed": exec_passed,
        "executable_failed": exec_failed, "paper_ignored": contract["paper_count"],
        "failures": failures, "errors": [], "contract": contract,
    }


def reconcile_complexity(lang: Any, source_code: Any, limits: Any = None) -> dict[str, Any]:
    try:
        report = analyze_code(lang, source_code, limits=limits)
    except ValueError as exc:
        if not str(exc).startswith("Invalid Python syntax:"):
            raise
        eff = default_limits("python") if limits is None else check_limits("python", {"cc": 0, "nesting": 0, "lines": 0}, limits)["limits"]
        return {
            "lang": "python", "syntax_valid": False, "passed": False,
            "syntax_error": str(exc), "limits": eff, "total_functions": 0,
            "violating_functions": [], "report": None,
        }
    violating = [
        {"name": fn["name"], "cc": fn["cc"], "nesting": fn["nesting"], "lines": fn["lines"], "violations": fn["violations"]}
        for fn in report["functions"] if not fn["passed"]
    ]
    return {
        "lang": report["lang"], "syntax_valid": True, "passed": report["passed"],
        "syntax_error": "", "limits": report["limits"],
        "total_functions": len(report["functions"]),
        "violating_functions": violating, "report": report,
    }


def attribute_exam_outcome(
    unit: Any, kp3_result: Any, complexity_result: Any,
    kp4_result: Any = None, schema_version: Any = DEFAULT_SCHEMA_VERSION,
) -> dict[str, Any]:
    clean_unit = require_non_empty_str(unit, "unit")
    _validate_dict_keys(kp3_result, "kp3_result", _KP3_REQUIRED_KEYS)
    _validate_dict_keys(complexity_result, "complexity_result", _COMPLEXITY_REQUIRED_KEYS)
    if kp4_result is not None:
        _validate_dict_keys(kp4_result, "kp4_result", _KP4_REQUIRED_KEYS)
    category, blame_role, next_action = _classify_failure(
        kp3_result, complexity_result, kp4_result
    )
    envelope = _build_attrib_envelope(
        clean_unit, category, blame_role, next_action,
        kp3_result, complexity_result, kp4_result, schema_version,
    )
    return {
        "unit": clean_unit, "passed": category == "pass", "category": category,
        "blame_role": blame_role, "next_action": next_action, "envelope": envelope,
    }
