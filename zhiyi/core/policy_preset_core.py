"""Pure, deterministic policy preset & gate verdict core (Layer 1 — System Core)."""

from typing import Any

from zhiyi.core import fact_envelope_core

NON_OVERRIDABLE_INVARIANTS: tuple[str, ...] = (
    "sandbox_fail_closed",
    "role_isolation",
    "sync_report_verify",
    "paper_not_pr_proof",
    "custom_gate_sandboxed",
)
INVARIANT_SET: frozenset[str] = frozenset(NON_OVERRIDABLE_INVARIANTS)
VALID_PRESETS: frozenset[str] = frozenset({"strict", "guided"})
VALID_GATE_MODES: frozenset[str] = frozenset({"block", "warn", "off"})
VALID_TOOL_STATUSES: frozenset[str] = frozenset(
    {"ok", "missing", "timeout", "corrupt_json", "exec_error"}
)
VALID_CONFIG_SOURCES: frozenset[str] = frozenset({"repo", "user"})
VALID_ACCEPTANCE_TYPES: frozenset[str] = frozenset({"executable", "paper"})
VALID_STAGES: frozenset[str] = frozenset({"kp1", "kp4", "pr"})
VALID_FINDING_STATUSES: frozenset[str] = frozenset(
    {"open", "confirmed", "rejected", "needs-info"}
)
VALID_CONFIRMED_BY: frozenset[str] = frozenset({"rule", "ai", "unchecked"})
_PRESET_DEFAULT_MODE: dict[str, str] = {"strict": "block", "guided": "warn"}
DEFAULT_PRESET_GATES: dict[str, dict[str, str]] = {
    "strict": {
        "tool_missing": "block",
        "schema_mismatch": "block",
        "rule_failure": "block",
        "acceptance_executable": "block",
        "manifest_hash": "block",
        "env_missing": "block",
        "product_review": "block",
        "unchecked_scope": "block",
    },
    "guided": {
        "tool_missing": "warn",
        "schema_mismatch": "warn",
        "rule_failure": "warn",
        "acceptance_executable": "warn",
        "manifest_hash": "warn",
        "env_missing": "warn",
        "product_review": "warn",
        "unchecked_scope": "warn",
    },
}
_TOOL_STATUS_META: dict[str, tuple[str, str, str]] = {
    "missing": ("tool_missing", "tool_missing", "tool {tool} is not installed"),
    "timeout": ("timeout", "unchecked_scope", "tool {tool} failed (timeout)"),
    "corrupt_json": ("corrupt_json", "unchecked_scope", "tool {tool} failed (corrupt_json)"),
    "exec_error": ("exec_error", "unchecked_scope", "tool {tool} failed (exec_error)"),
}


def _require_bool(value: Any, field_name: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{field_name} must be a bool")
    return value


def _require_dict(value: Any, field_name: str) -> dict[Any, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be a dict")
    return value


def _validate_choice(value: Any, allowed: frozenset[str], field_name: str) -> str:
    cleaned = fact_envelope_core.require_non_empty_str(value, field_name).lower()
    if cleaned not in allowed:
        raise ValueError(f"invalid {field_name}: {cleaned!r}")
    return cleaned


def _apply_gate_overrides(gates: dict[str, str], gate_overrides: Any) -> list[str]:
    if gate_overrides is None:
        return []
    overrides = _require_dict(gate_overrides, "gate_overrides")
    violations: list[str] = []
    for raw_key, raw_mode in overrides.items():
        key = fact_envelope_core.require_non_empty_str(raw_key, "gate_name").lower()
        mode = _validate_choice(raw_mode, VALID_GATE_MODES, f"gate mode for {key}")
        if key in INVARIANT_SET:
            if mode != "block":
                violations.append(
                    f"{key}: cannot set non-overridable invariant to '{mode}'"
                )
        else:
            gates[key] = mode
    return sorted(set(violations))


def _validate_gate_map(raw_gates: Any) -> dict[str, str]:
    gates_dict = _require_dict(raw_gates, "policy.gates")
    cleaned: dict[str, str] = {}
    for raw_key, raw_mode in gates_dict.items():
        key = fact_envelope_core.require_non_empty_str(raw_key, "gate_name").lower()
        mode = _validate_choice(raw_mode, VALID_GATE_MODES, f"gate mode for {key}")
        cleaned[key] = mode
    return cleaned


def _validate_policy(policy: Any) -> tuple[str, dict[str, str], list[str]]:
    pol = _require_dict(policy, "policy")
    preset = _validate_choice(pol.get("preset"), VALID_PRESETS, "policy.preset")
    gates = _validate_gate_map(pol.get("gates"))
    invariants = _require_dict(pol.get("invariants"), "policy.invariants")
    raw_viols = pol.get("invariant_violations", [])
    if not isinstance(raw_viols, list):
        raise ValueError("policy.invariant_violations must be a list")
    violations = [
        fact_envelope_core.require_non_empty_str(v, "invariant_violation")
        for v in raw_viols
    ]
    for inv in NON_OVERRIDABLE_INVARIANTS:
        if invariants.get(inv) != "block":
            violations.append(f"{inv}: invariant must remain locked to 'block'")
    return (preset, gates, violations)


def _collect_sandbox_violation(sandbox_status: Any, violations: list[str]) -> None:
    if sandbox_status is None:
        return
    status = _require_dict(sandbox_status, "sandbox_status")
    if status.get("allowed") is not True or status.get("fail_closed") is True:
        raw_reason = status.get("reason")
        reason = "sandbox policy denied execution"
        if isinstance(raw_reason, str) and raw_reason.strip():
            reason = raw_reason.strip()
        violations.append(f"sandbox_fail_closed: {reason}")


def _record_gate_outcome(
    mode: str, message: str, blocking: list[str], warnings: list[str]
) -> None:
    if mode == "block":
        blocking.append(message)
    elif mode == "warn":
        warnings.append(message)


def _collect_role_and_report_checks(
    checks: dict[Any, Any], violations: list[str]
) -> None:
    if not _require_bool(checks.get("role_isolation_ok", True), "role_isolation_ok"):
        violations.append("role_isolation: role whitelist isolation check failed")
    if not _require_bool(checks.get("report_verified", True), "report_verified"):
        violations.append(
            "sync_report_verify: auditor report failed synchronous verification"
        )
    builder = checks.get("builder_isolation")
    if builder is not None:
        bdict = _require_dict(builder, "builder_isolation")
        if bdict.get("allowed") is not True or bdict.get("fail_closed") is True:
            violations.append(
                "role_isolation: code builder CLI physical isolation failed"
            )


def _collect_acceptance_check(
    checks: dict[Any, Any], gates: dict[str, str], preset: str,
    blocking: list[str], warnings: list[str], violations: list[str],
) -> None:
    raw = checks.get("acceptance_check")
    if raw is None:
        return
    acc = _require_dict(raw, "acceptance_check")
    inv_viol = acc.get("invariant_violation", "")
    if isinstance(inv_viol, str) and inv_viol.strip():
        violations.append(inv_viol.strip())
    elif acc.get("allowed") is False:
        gate = fact_envelope_core.require_non_empty_str(acc.get("gate"), "acceptance_check.gate").lower()
        acc_type = fact_envelope_core.require_non_empty_str(acc.get("acceptance_type"), "acceptance_check.acceptance_type")
        stage = fact_envelope_core.require_non_empty_str(acc.get("stage"), "acceptance_check.stage")
        mode = gates.get(gate, _PRESET_DEFAULT_MODE[preset])
        _record_gate_outcome(mode, f"acceptance:{acc_type}:{stage}: acceptance check failed", blocking, warnings)


def _collect_custom_gate_checks(
    checks: dict[Any, Any], violations: list[str]
) -> None:
    raw_list = checks.get("custom_gate_checks")
    if raw_list is None:
        return
    if not isinstance(raw_list, list):
        raise ValueError("custom_gate_checks must be a list")
    for item in raw_list:
        entry = _require_dict(item, "custom_gate_check")
        inv_viol = entry.get("invariant_violation", "")
        if isinstance(inv_viol, str) and inv_viol.strip():
            violations.append(inv_viol.strip())


def _collect_tool_blind_spots(
    checks: dict[Any, Any], gates: dict[str, str], preset: str,
    blocking: list[str], warnings: list[str], tool_unchecked: list[dict[str, str]],
) -> None:
    raw_spots = checks.get("tool_blind_spots")
    if raw_spots is None:
        return
    if not isinstance(raw_spots, list):
        raise ValueError("tool_blind_spots must be a list")
    default_mode = _PRESET_DEFAULT_MODE[preset]
    for raw_spot in raw_spots:
        spot = _require_dict(raw_spot, "tool_blind_spot")
        if spot.get("unchecked_entry") is None:
            continue
        entry = _require_dict(spot["unchecked_entry"], "unchecked_entry")
        item = fact_envelope_core.require_non_empty_str(entry.get("item"), "item")
        reason = fact_envelope_core.require_non_empty_str(entry.get("reason"), "reason")
        gate = fact_envelope_core.require_non_empty_str(spot.get("gate"), "gate").lower()
        cat = fact_envelope_core.require_non_empty_str(spot.get("category"), "category")
        tool_unchecked.append({"item": item, "reason": reason})
        _record_gate_outcome(gates.get(gate, default_mode), f"{cat}:{item}: {reason}", blocking, warnings)


def _classify_single_finding(
    finding: Any, gates: dict[str, str], preset: str,
    blocking: list[str], warnings: list[str], env_unchecked: list[dict[str, str]],
) -> None:
    fdict = _require_dict(finding, "finding")
    logical_id = fact_envelope_core.require_non_empty_str(fdict.get("logical_id"), "logical_id")
    summary = fact_envelope_core.require_non_empty_str(fdict.get("summary"), "summary")
    confirmed_by = _validate_choice(fdict.get("confirmed_by"), VALID_CONFIRMED_BY, "confirmed_by")
    status = _validate_choice(fdict.get("status", "open"), VALID_FINDING_STATUSES, "status")
    if status == "rejected":
        return
    if confirmed_by == "rule":
        raw_gate = fdict.get("gate")
        gate_key = "rule_failure" if raw_gate is None else fact_envelope_core.require_non_empty_str(raw_gate, "finding.gate").lower()
        fallback = gates.get("rule_failure", _PRESET_DEFAULT_MODE[preset])
        _record_gate_outcome(gates.get(gate_key, fallback), f"{logical_id}: {summary}", blocking, warnings)
    elif confirmed_by == "ai":
        warnings.append(f"[ai] {logical_id}: {summary}")
    else:
        env_unchecked.append({"item": logical_id, "reason": summary})


def _apply_unchecked_gate(
    unchecked: list[dict[str, str]], gates: dict[str, str], preset: str,
    blocking: list[str], warnings: list[str],
) -> None:
    mode = gates.get("unchecked_scope", _PRESET_DEFAULT_MODE[preset])
    for entry in unchecked:
        msg = f"unchecked:{entry['item']}: {entry['reason']}"
        _record_gate_outcome(mode, msg, blocking, warnings)


def _build_verdict(
    preset: str, blocking: list[str], warnings: list[str],
    unchecked: list[dict[str, str]], violations: list[str],
) -> dict[str, Any]:
    clean_viols = sorted(set(violations))
    clean_block = sorted(set(blocking))
    clean_warn = sorted(set(warnings))
    disclosures = fact_envelope_core.normalize_unchecked_scope(unchecked)
    if clean_viols:
        status, exit_code, allow_llm = "block", 3, False
    elif clean_block:
        status, exit_code, allow_llm = "block", 1, False
    elif clean_warn or disclosures:
        status, exit_code, allow_llm = "warn", 0, True
    else:
        status, exit_code, allow_llm = "pass", 0, True
    return {
        "status": status, "exit_code": exit_code, "allow_llm_audit": allow_llm,
        "preset": preset, "blocking_reasons": clean_block, "warnings": clean_warn,
        "unchecked_disclosures": disclosures, "invariant_violations": clean_viols,
    }


def resolve_policy(
    preset: str = "strict", gate_overrides: dict[Any, Any] | None = None
) -> dict[str, Any]:
    clean_preset = _validate_choice(preset, VALID_PRESETS, "preset")
    gates = dict(DEFAULT_PRESET_GATES[clean_preset])
    invariants = {inv: "block" for inv in NON_OVERRIDABLE_INVARIANTS}
    violations = _apply_gate_overrides(gates, gate_overrides)
    return {
        "preset": clean_preset,
        "invariants": invariants,
        "gates": gates,
        "invariant_violations": violations,
        "valid": len(violations) == 0,
    }


def classify_tool_blind_spot(
    tool_name: str, status: str, reported_version: Any = None,
    min_supported: str = "1.0.0", max_major: int = 1, detail: str = "",
) -> dict[str, Any]:
    tool = fact_envelope_core.require_non_empty_str(tool_name, "tool_name")
    st = _validate_choice(status, VALID_TOOL_STATUSES, "status")
    if type(detail) is not str:
        raise ValueError("detail must be a string")
    if st == "ok":
        compat = fact_envelope_core.check_schema_compatibility(
            reported_version, min_supported, max_major
        )
        if compat["compatible"]:
            return {"tool": tool, "category": "checked", "gate": "", "unchecked_entry": None}
        return {
            "tool": tool, "category": "schema_mismatch", "gate": "schema_mismatch",
            "unchecked_entry": {"item": f"tool:{tool}", "reason": compat["reason"]},
        }
    category, gate, tmpl = _TOOL_STATUS_META[st]
    reason = detail.strip() or tmpl.format(tool=tool)
    return {
        "tool": tool, "category": category, "gate": gate,
        "unchecked_entry": {"item": f"tool:{tool}", "reason": reason},
    }


def check_custom_gate_execution(
    gate_name: str, config_source: str, sandboxed: bool, user_trusted: bool = False
) -> dict[str, Any]:
    gate = fact_envelope_core.require_non_empty_str(gate_name, "gate_name")
    src = _validate_choice(config_source, VALID_CONFIG_SOURCES, "config_source")
    _require_bool(sandboxed, "sandboxed")
    _require_bool(user_trusted, "user_trusted")
    if sandboxed:
        return {"gate": gate, "allowed": True, "execution_mode": "sandboxed", "invariant_violation": ""}
    if src == "user" and user_trusted:
        return {"gate": gate, "allowed": True, "execution_mode": "user_trusted_host", "invariant_violation": ""}
    if src == "repo":
        msg = f"custom_gate_sandboxed: repo custom gate '{gate}' cannot run unsandboxed on host"
        return {"gate": gate, "allowed": False, "execution_mode": "rejected", "invariant_violation": msg}
    msg = f"custom_gate_sandboxed: user custom gate '{gate}' requires sandbox or explicit user trust"
    return {"gate": gate, "allowed": False, "execution_mode": "rejected", "invariant_violation": msg}


def check_acceptance_proof(
    acceptance_type: str, stage: str, passed: bool
) -> dict[str, Any]:
    acc_type = _validate_choice(acceptance_type, VALID_ACCEPTANCE_TYPES, "acceptance_type")
    stg = _validate_choice(stage, VALID_STAGES, "stage")
    _require_bool(passed, "passed")
    if acc_type == "paper" and stg in {"kp4", "pr"}:
        msg = f"paper_not_pr_proof: paper acceptance cannot serve as final proof for stage '{stg}'"
        return {
            "acceptance_type": "paper", "stage": stg, "allowed": False,
            "invariant_violation": msg, "gate": "acceptance_executable",
        }
    if not passed:
        gate = "acceptance_executable" if acc_type == "executable" else "paper_walkthrough"
        return {
            "acceptance_type": acc_type, "stage": stg, "allowed": False,
            "invariant_violation": "", "gate": gate,
        }
    return {
        "acceptance_type": acc_type, "stage": stg, "allowed": True,
        "invariant_violation": "", "gate": "",
    }


def evaluate_gate_verdict(
    merged_envelope: dict[Any, Any], policy: dict[Any, Any],
    sandbox_status: dict[Any, Any] | None = None,
    runtime_checks: dict[Any, Any] | None = None,
) -> dict[str, Any]:
    env = _require_dict(merged_envelope, "merged_envelope")
    findings = env.get("findings")
    if not isinstance(findings, list):
        raise ValueError("merged_envelope.findings must be a list")
    env_unchecked = fact_envelope_core.normalize_unchecked_scope(env.get("unchecked_scope"))
    preset, gates, violations = _validate_policy(policy)
    checks = {} if runtime_checks is None else _require_dict(runtime_checks, "runtime_checks")
    blocking, warnings, tool_unchecked = [], [], []
    _collect_sandbox_violation(sandbox_status, violations)
    _collect_role_and_report_checks(checks, violations)
    _collect_acceptance_check(checks, gates, preset, blocking, warnings, violations)
    _collect_custom_gate_checks(checks, violations)
    _collect_tool_blind_spots(checks, gates, preset, blocking, warnings, tool_unchecked)
    for finding in findings:
        _classify_single_finding(finding, gates, preset, blocking, warnings, env_unchecked)
    norm_env = fact_envelope_core.normalize_unchecked_scope(env_unchecked)
    _apply_unchecked_gate(norm_env, gates, preset, blocking, warnings)
    return _build_verdict(preset, blocking, warnings, norm_env + tool_unchecked, violations)
