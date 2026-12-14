"""Pure, deterministic KP1/KP2a/KP2b/KP3 prep & design core (Layer 1 — System Core)."""

import keyword
import re
from typing import Any

from zhiyi.core.decision_ledger_core import evaluate_blocking_gate
from zhiyi.core.fact_envelope_core import require_non_empty_str
from zhiyi.core.role_access_core import validate_dispatch_boundary

DEFAULT_MAX_CC: int = 6
DEFAULT_MAX_NESTING: int = 3
DEFAULT_MAX_LINES: int = 25
VALID_ACCEPTANCE_KINDS: frozenset[str] = frozenset({"executable", "paper"})
VALID_VISIBILITIES: frozenset[str] = frozenset({"public", "helper"})
_SPEC_ID_RE: re.Pattern[str] = re.compile(
    r"\bSPEC-[A-Z][A-Z0-9]*-[0-9]{2,}\b", re.ASCII
)
_OPEN_AMBIGUITY_RE: re.Pattern[str] = re.compile(
    r"\[OPEN_AMBIGUITY(?::([^\]]*))?\]", re.ASCII
)
_IDENTIFIER_RE: re.Pattern[str] = re.compile(
    r"\A[A-Za-z_][A-Za-z0-9_]*\Z", re.ASCII
)


def _validate_int_min(value: Any, field_name: str, minimum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{field_name} must be an int")
    if value < minimum:
        raise ValueError(f"{field_name} must be >= {minimum}")
    return value


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_valid_identifier(value: Any) -> bool:
    return (
        isinstance(value, str)
        and _IDENTIFIER_RE.fullmatch(value) is not None
        and not keyword.iskeyword(value)
    )


def _validate_str_list(items: Any, field_name: str, allow_empty: bool = True) -> list[str]:
    if not isinstance(items, list):
        raise TypeError(f"{field_name} must be a list")
    if not allow_empty and not items:
        raise ValueError(f"{field_name} must not be empty")
    return [require_non_empty_str(item, field_name) for item in items]


def _parse_ambiguity_match(match: re.Match[str], line_num: int) -> dict[str, Any]:
    raw_body = (match.group(1) or "").strip()
    if "|" in raw_body:
        raw_topic, raw_question = raw_body.split("|", 1)
        topic = raw_topic.strip()
        question = raw_question.strip()
    else:
        topic = raw_body
        question = ""
    if not topic:
        topic = f"line-{line_num}"
    return {"line": line_num, "topic": topic, "question": question, "raw": match.group(0)}


def _validate_acceptance_case_id_spec(
    case: dict[str, Any], idx: int, seen_ids: set[str],
    valid_spec_set: frozenset[str] | None, errors: list[str],
) -> None:
    raw_id = case.get("id")
    if not _is_non_empty_str(raw_id):
        errors.append(f"case[{idx}]:invalid_id")
    elif raw_id.strip() in seen_ids:
        errors.append(f"case[{idx}]:duplicate_id:{raw_id.strip()}")
    else:
        seen_ids.add(raw_id.strip())
    raw_spec = case.get("spec_id")
    if not _is_non_empty_str(raw_spec):
        errors.append(f"case[{idx}]:invalid_spec_id")
    elif valid_spec_set is not None and raw_spec.strip() not in valid_spec_set:
        errors.append(f"case[{idx}]:unknown_spec_id:{raw_spec.strip()}")


def _validate_acceptance_case_kind(
    case: dict[str, Any], idx: int, errors: list[str]
) -> str | None:
    kind = case.get("kind")
    if not isinstance(kind, str) or kind not in VALID_ACCEPTANCE_KINDS:
        errors.append(f"case[{idx}]:invalid_kind")
        return None
    if kind == "executable":
        has_cmd = _is_non_empty_str(case.get("command"))
        has_io = None not in (case.get("input"), case.get("expected"))
        if not has_cmd and not has_io:
            errors.append(f"case[{idx}]:executable_missing_runner_spec")
    return kind


def _scan_acceptance_cases(
    cases: Any, valid_spec_set: frozenset[str] | None, errors: list[str]
) -> tuple[int, int, int]:
    if not isinstance(cases, list):
        errors.append("cases_must_be_list")
        return (0, 0, 0)
    if not cases:
        errors.append("cases_must_not_be_empty")
        return (0, 0, 0)
    seen_ids: set[str] = set()
    counts: dict[str | None, int] = {"executable": 0, "paper": 0, None: 0}
    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            errors.append(f"case[{idx}]:not_a_dict")
            continue
        _validate_acceptance_case_id_spec(case, idx, seen_ids, valid_spec_set, errors)
        if not _is_non_empty_str(case.get("description")):
            errors.append(f"case[{idx}]:invalid_description")
        kind = _validate_acceptance_case_kind(case, idx, errors)
        counts[kind] += 1
    return (len(cases), counts["executable"], counts["paper"])


def _collect_kp1_blocking_reasons(
    spec_info: dict[str, Any], acc_info: dict[str, Any], decision_gate: dict[str, Any]
) -> list[str]:
    checks = (
        (not spec_info["has_spec_ids"], "missing_spec_ids"),
        (spec_info["has_open_ambiguities"], "open_ambiguities"),
        (not acc_info["valid"], "invalid_acceptance"),
        (bool(decision_gate["open_ids"]), "open_decisions"),
        (bool(decision_gate["stale_ids"]), "stale_decisions"),
    )
    return [reason for flagged, reason in checks if flagged]


def _validate_fn_budget_fields(
    entry: dict[str, Any], idx: int, limits: dict[str, int], errors: list[str]
) -> None:
    specs = (
        ("cc", 1, limits["max_cc"]),
        ("nesting", 0, limits["max_nesting"]),
        ("lines", 1, limits["max_lines"]),
    )
    for field, minimum, limit in specs:
        val = entry.get(field)
        if type(val) is not int or val < minimum:
            errors.append(f"fn[{idx}]:invalid_{field}")
        elif val > limit:
            errors.append(f"fn[{idx}]:{field}_exceeds_budget:{val}>{limit}")


def _validate_fn_visibility(
    entry: dict[str, Any], idx: int, valid_name: str | None, errors: list[str]
) -> str | None:
    is_private = valid_name is not None and valid_name.startswith("_")
    default_vis = "helper" if is_private else "public"
    vis = entry.get("visibility", default_vis)
    if not isinstance(vis, str) or vis not in VALID_VISIBILITIES:
        errors.append(f"fn[{idx}]:invalid_visibility")
        return None
    return vis


def _validate_fn_lock_entry(
    entry: Any, idx: int, seen_names: set[str], limits: dict[str, int], errors: list[str]
) -> tuple[str | None, str | None]:
    if not isinstance(entry, dict):
        errors.append(f"fn[{idx}]:not_a_dict")
        return (None, None)
    raw_name = entry.get("name")
    valid_name: str | None = None
    if not _is_valid_identifier(raw_name):
        errors.append(f"fn[{idx}]:invalid_name")
    elif raw_name in seen_names:
        errors.append(f"fn[{idx}]:duplicate_name:{raw_name}")
    else:
        seen_names.add(raw_name)
        valid_name = raw_name
    vis = _validate_fn_visibility(entry, idx, valid_name, errors)
    _validate_fn_budget_fields(entry, idx, limits, errors)
    if None in (valid_name, vis):
        return (None, None)
    return (valid_name, vis)


def _has_property_declarations(cases_doc: dict[str, Any]) -> bool:
    if cases_doc.get("property_cases") is True:
        return True
    props = cases_doc.get("properties")
    if not isinstance(props, list) or not props:
        return False
    return all(
        _is_non_empty_str(p.get("id") if isinstance(p, dict) else p) for p in props
    )


def _tally_single_test_case(
    case: Any, idx: int, public_set: frozenset[str],
    normal: dict[str, int], invalid: dict[str, int], errors: list[str],
) -> None:
    if not isinstance(case, dict):
        errors.append(f"case[{idx}]:not_a_dict")
        return
    raw_fn = case.get("function")
    if not _is_non_empty_str(raw_fn):
        errors.append(f"case[{idx}]:invalid_function")
        return
    raises = case.get("raises")
    if raises is not None and not _is_non_empty_str(raises):
        errors.append(f"case[{idx}]:invalid_raises")
        return
    fn_name = raw_fn.strip()
    if fn_name in public_set:
        {True: normal, False: invalid}[raises is None][fn_name] += 1


def _evaluate_test_cases(
    cases: Any, public_set: frozenset[str], errors: list[str]
) -> tuple[dict[str, dict[str, int]], list[str], list[str]]:
    normal: dict[str, int] = dict.fromkeys(public_set, 0)
    invalid: dict[str, int] = dict.fromkeys(public_set, 0)
    if not isinstance(cases, list):
        errors.append("cases_must_be_list")
    else:
        for idx, case in enumerate(cases):
            _tally_single_test_case(case, idx, public_set, normal, invalid, errors)
    coverage: dict[str, dict[str, int]] = {}
    missing_normal: list[str] = []
    missing_invalid: list[str] = []
    for fn_name in sorted(public_set):
        coverage[fn_name] = {"normal": normal[fn_name], "invalid": invalid[fn_name]}
        if normal[fn_name] == 0:
            missing_normal.append(fn_name)
            errors.append(f"missing_normal_case:{fn_name}")
        if invalid[fn_name] == 0:
            missing_invalid.append(fn_name)
            errors.append(f"missing_invalid_case:{fn_name}")
    return (coverage, missing_normal, missing_invalid)


def _parse_function_spec(
    function_spec: dict[str, Any],
) -> tuple[str, list[str], list[str], dict[str, int]]:
    signature = require_non_empty_str(function_spec.get("signature"), "signature")
    rules = _validate_str_list(function_spec.get("rules"), "rules", allow_empty=False)
    raw_const = function_spec.get("constants")
    constants = (
        [] if raw_const is None else _validate_str_list(raw_const, "constants")
    )
    raw_budget = function_spec.get("budget")
    if raw_budget is not None and not isinstance(raw_budget, dict):
        raise TypeError("budget must be a dict or None")
    src = {} if raw_budget is None else raw_budget
    budget = {
        "max_cc": _validate_int_min(src.get("max_cc", DEFAULT_MAX_CC), "max_cc", 1),
        "max_nesting": _validate_int_min(
            src.get("max_nesting", DEFAULT_MAX_NESTING), "max_nesting", 1
        ),
        "max_lines": _validate_int_min(
            src.get("max_lines", DEFAULT_MAX_LINES), "max_lines", 1
        ),
    }
    return (signature, rules, constants, budget)


def _check_builder_boundary(
    filename: str, upstream: list[str], extra_artifacts: Any, file_paths: Any
) -> dict[str, Any]:
    extra = {} if extra_artifacts is None else extra_artifacts
    paths = [] if file_paths is None else file_paths
    if not isinstance(extra, dict):
        raise TypeError("extra_artifacts must be a dict or None")
    if not isinstance(paths, list):
        raise TypeError("file_paths must be a list or None")
    artifact_map = {**extra, "prompt_fn": filename, "upstream_signatures": upstream}
    boundary = validate_dispatch_boundary(
        "code_builder", artifact_map, file_paths=[filename, *paths]
    )
    if not boundary["allowed"]:
        raise ValueError(f"code_builder boundary violation: {boundary['violations']}")
    return boundary


def _format_builder_prompt(
    fn_name: str, signature: str, rules: list[str],
    constants: list[str], upstream: list[str], budget: dict[str, int],
) -> str:
    budget_line = (
        f"CC <= {budget['max_cc']}, nesting <= {budget['max_nesting']}, "
        f"non-empty lines <= {budget['max_lines']}"
    )
    lines = [
        f"# Target Function: {fn_name}", "## Signature", signature,
        "## Complexity Budget", budget_line, "## Rules",
        *(f"- {rule}" for rule in rules),
        "## Constants", *(f"- {item}" for item in (constants or ["(none)"])),
        "## Upstream Signatures", *(f"- {sig}" for sig in (upstream or ["(none)"])),
    ]
    return "\n".join(lines)


def parse_spec_markers(spec_text: Any) -> dict[str, Any]:
    if not isinstance(spec_text, str):
        raise TypeError("spec_text must be a str")
    if not spec_text.strip():
        raise ValueError("spec_text must not be empty")
    normalized = spec_text.replace("\r\n", "\n").replace("\r", "\n")
    spec_ids = list(dict.fromkeys(_SPEC_ID_RE.findall(normalized)))
    ambiguities: list[dict[str, Any]] = []
    for line_num, line in enumerate(normalized.split("\n"), start=1):
        for match in _OPEN_AMBIGUITY_RE.finditer(line):
            ambiguities.append(_parse_ambiguity_match(match, line_num))
    return {
        "spec_ids": sorted(spec_ids),
        "ambiguities": ambiguities,
        "has_spec_ids": bool(spec_ids),
        "has_open_ambiguities": bool(ambiguities),
    }


def validate_acceptance_contract(acceptance: Any, valid_spec_ids: Any = None) -> dict[str, Any]:
    if not isinstance(acceptance, dict):
        raise TypeError("acceptance must be a dict")
    spec_set = (
        None if valid_spec_ids is None else frozenset(_validate_str_list(valid_spec_ids, "valid_spec_ids"))
    )
    errors: list[str] = []
    raw_unit = acceptance.get("unit")
    if _is_non_empty_str(raw_unit):
        unit = raw_unit.strip()
    else:
        unit = ""
        errors.append("missing_or_invalid_unit")
    total, exec_cnt, paper_cnt = _scan_acceptance_cases(acceptance.get("cases"), spec_set, errors)
    valid, has_exec = not errors, exec_cnt > 0
    return {
        "valid": valid, "unit": unit, "total_cases": total,
        "executable_count": exec_cnt, "paper_count": paper_cnt,
        "has_executable_coverage": has_exec, "paper_only": exec_cnt == 0 and paper_cnt > 0,
        "pr_eligible": valid and has_exec, "errors": errors,
    }


def evaluate_kp1_prep(
    spec_text: Any, acceptance: Any, reconciled_decisions: Any = None
) -> dict[str, Any]:
    spec_info = parse_spec_markers(spec_text)
    valid_specs = spec_info["spec_ids"] if spec_info["has_spec_ids"] else None
    acc_info = validate_acceptance_contract(acceptance, valid_spec_ids=valid_specs)
    decisions = [] if reconciled_decisions is None else reconciled_decisions
    decision_gate = evaluate_blocking_gate(decisions)
    blocking_reasons = _collect_kp1_blocking_reasons(spec_info, acc_info, decision_gate)
    warnings = ["paper_only_acceptance"] if acc_info["paper_only"] else []
    return {
        "ready": not blocking_reasons,
        "blocking_reasons": blocking_reasons,
        "warnings": warnings,
        "spec_ids": spec_info["spec_ids"],
        "open_ambiguities": spec_info["ambiguities"],
        "acceptance": acc_info,
        "decision_gate": decision_gate,
    }


def validate_function_list_lock(
    function_lock: Any, max_cc: Any = DEFAULT_MAX_CC, max_nesting: Any = DEFAULT_MAX_NESTING, max_lines: Any = DEFAULT_MAX_LINES
) -> dict[str, Any]:
    if not isinstance(function_lock, list):
        raise TypeError("function_lock must be a list")
    budget = {
        "max_cc": _validate_int_min(max_cc, "max_cc", 1),
        "max_nesting": _validate_int_min(max_nesting, "max_nesting", 1),
        "max_lines": _validate_int_min(max_lines, "max_lines", 1),
    }
    errors, seen_names, buckets = [], set(), {"public": [], "helper": []}
    if not function_lock:
        errors.append("empty_function_lock")
    else:
        for idx, entry in enumerate(function_lock):
            name, vis = _validate_fn_lock_entry(entry, idx, seen_names, budget, errors)
            if None not in (name, vis):
                buckets[vis].append(name)
        if not buckets["public"]:
            errors.append("no_public_functions")
    return {
        "valid": not errors, "total_functions": len(function_lock), "public_functions": buckets["public"],
        "helper_functions": buckets["helper"], "budget": budget, "errors": errors,
    }


def validate_test_depth_contract(
    public_functions: Any, cases_doc: Any, require_properties: Any = False
) -> dict[str, Any]:
    clean_fns = _validate_str_list(public_functions, "public_functions", allow_empty=False)
    public_set = frozenset(clean_fns)
    if len(public_set) != len(clean_fns):
        raise ValueError("public_functions must not contain duplicates")
    if not isinstance(cases_doc, dict):
        raise TypeError("cases_doc must be a dict")
    if not isinstance(require_properties, bool):
        raise TypeError("require_properties must be a bool")
    errors: list[str] = []
    coverage, missing_normal, missing_invalid = _evaluate_test_cases(
        cases_doc.get("cases"), public_set, errors
    )
    has_properties = _has_property_declarations(cases_doc)
    if require_properties and not has_properties:
        errors.append("missing_property_tests")
    return {
        "valid": not errors, "coverage": coverage,
        "missing_normal": missing_normal, "missing_invalid": missing_invalid,
        "has_properties": has_properties, "errors": errors,
    }


def assemble_builder_prompt(
    function_name: Any, function_spec: Any, upstream_signatures: Any = None,
    extra_artifacts: Any = None, file_paths: Any = None,
) -> dict[str, Any]:
    if not isinstance(function_name, str):
        raise TypeError("function_name must be a str")
    if not _is_valid_identifier(function_name):
        raise ValueError(f"invalid function_name: {function_name!r}")
    if not isinstance(function_spec, dict):
        raise TypeError("function_spec must be a dict")
    signature, rules, constants, budget = _parse_function_spec(function_spec)
    upstream = [] if upstream_signatures is None else _validate_str_list(
        upstream_signatures, "upstream_signatures"
    )
    filename = f"prompt_{function_name}.txt"
    boundary = _check_builder_boundary(filename, upstream, extra_artifacts, file_paths)
    prompt_text = _format_builder_prompt(
        function_name, signature, rules, constants, upstream, budget
    )
    return {"filename": filename, "prompt_text": prompt_text, "boundary": boundary}
