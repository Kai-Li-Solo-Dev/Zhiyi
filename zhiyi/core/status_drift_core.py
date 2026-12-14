"""Pure, deterministic unit lifecycle, drift detection, and status envelope core (Layer 2)."""

from typing import Any

from zhiyi.core import decision_ledger_core, guard_scope_core, kp_exam_attrib_core
from zhiyi.core.fact_envelope_core import normalize_envelope, require_non_empty_str

ENVELOPE_SOURCE: str = "status_drift_core"
DEFAULT_SCHEMA_VERSION: str = "1.0.0"
UNIT_STAGES: tuple[str, ...] = (
    "init",
    "kp1_prep",
    "kp2_design",
    "kp3_build",
    "kp4_verify",
    "sealed",
    "halted",
)
VALID_STAGES: frozenset[str] = frozenset(UNIT_STAGES)
STAGE_TRANSITIONS: dict[str, frozenset[str]] = {
    "init": frozenset({"kp1_prep", "halted"}),
    "kp1_prep": frozenset({"kp2_design", "halted"}),
    "kp2_design": frozenset({"kp1_prep", "kp3_build", "halted"}),
    "kp3_build": frozenset({"kp2_design", "kp4_verify", "halted"}),
    "kp4_verify": frozenset({"kp2_design", "kp3_build", "sealed", "halted"}),
    "sealed": frozenset(),
    "halted": frozenset({"kp1_prep", "kp2_design", "kp3_build"}),
}
DRIFT_SIGNALS: tuple[str, ...] = (
    "consecutive_failures",
    "design_churn",
    "builder_resubmits",
    "guard_strikes",
    "complexity_drift",
)
SEVERITY_LEVELS: tuple[str, ...] = ("none", "warn", "escalate", "halt")
SEVERITY_RANK: dict[str, int] = {"none": 0, "warn": 1, "escalate": 2, "halt": 3}
UNIT_STATUSES: frozenset[str] = frozenset({"sealed", "blocked", "halted", "in_progress"})
TARGET_ROLES: frozenset[str] = frozenset(
    {"human", "architect", "auditor", "code_builder", "none"}
)
DEFAULT_DRIFT_THRESHOLDS: dict[str, int] = {
    "consecutive_failures": 3,
    "design_churn": 3,
    "builder_resubmits": 3,
    "guard_warn": 1,
    "guard_escalate": 2,
    "guard_halt": 3,
    "complexity_drift_delta": 2,
}
_GATE_BOOL_KEYS: tuple[str, ...] = (
    "kp1_ready",
    "kp2_audited",
    "kp3_passed",
    "kp4_passed",
    "manifest_sealed",
    "halted",
)
_GATE_CHAIN: tuple[tuple[str, str], ...] = (
    ("kp1_ready", "kp2_audited"),
    ("kp2_audited", "kp3_passed"),
    ("kp3_passed", "kp4_passed"),
    ("kp4_passed", "manifest_sealed"),
)
_STAGE_RULES: tuple[tuple[str, str, str], ...] = (
    ("halted", "halted", "human_recovery"),
    ("manifest_sealed", "sealed", "none"),
    ("kp4_passed", "kp4_verify", "manifest_sealed"),
    ("kp3_passed", "kp4_verify", "kp4_passed"),
    ("kp2_audited", "kp3_build", "kp3_passed"),
    ("kp1_ready", "kp2_design", "kp2_audited"),
)
_HISTORY_KEYS: frozenset[str] = frozenset(
    {
        "exam_outcomes",
        "design_revisions",
        "builder_attempts",
        "guard_events",
        "complexity_snapshots",
    }
)
_VALID_EXAM_OUTCOMES: frozenset[str] = frozenset({"pass", "fail", "error"})
_ATTRIBUTION_REQUIRED_KEYS: tuple[str, ...] = (
    "passed",
    "category",
    "blame_role",
    "next_action",
)
_BLAME_TO_TARGET_ROLE: dict[str, str] = {
    "code_builder": "code_builder",
    "architect": "architect",
    "maintainer": "human",
    "none": "architect",
}
_STAGE_PROGRESSION: dict[str, tuple[str, str]] = {
    "kp1_prep": ("architect", "complete_kp1_prep"),
    "kp2_design": ("auditor", "run_kp2_design_audit"),
    "kp3_build": ("code_builder", "implement_unit_and_run_kp3"),
}


def _require_bool(value: Any, field_name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{field_name} must be a bool")
    return value


def _require_int_min(value: Any, field_name: str, minimum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{field_name} must be an int")
    if value < minimum:
        raise ValueError(f"{field_name} must be >= {minimum}")
    return value


def _require_str_in(value: Any, allowed: frozenset[str], field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a str")
    if value not in allowed:
        raise ValueError(f"invalid {field_name}: {value!r}")
    return value


def _normalize_gates(gates: Any) -> dict[str, bool]:
    if not isinstance(gates, dict):
        raise TypeError("gates must be a dict")
    unknown = set(gates.keys()) - set(_GATE_BOOL_KEYS)
    if unknown:
        raise ValueError(f"unknown gate keys: {sorted(map(str, unknown))!r}")
    return {k: _require_bool(gates.get(k, False), f"gates.{k}") for k in _GATE_BOOL_KEYS}


def _validate_gate_monotonicity(normalized: dict[str, bool]) -> None:
    for prereq, gate in _GATE_CHAIN:
        if normalized[gate] and not normalized[prereq]:
            raise ValueError(f"gate {gate!r} requires {prereq!r}")
    if normalized["manifest_sealed"] and normalized["halted"]:
        raise ValueError("gates cannot be both manifest_sealed and halted")


def _resolve_thresholds(thresholds: Any) -> dict[str, int]:
    cfg = dict(DEFAULT_DRIFT_THRESHOLDS)
    if thresholds is None:
        return cfg
    if not isinstance(thresholds, dict):
        raise TypeError("thresholds must be a dict")
    unknown = set(thresholds.keys()) - set(cfg.keys())
    if unknown:
        raise ValueError(f"unknown threshold keys: {sorted(map(str, unknown))!r}")
    for key, value in thresholds.items():
        cfg[key] = _require_int_min(value, f"thresholds.{key}", 1)
    return cfg


def _validate_history(history: Any) -> dict[str, Any]:
    if not isinstance(history, dict):
        raise TypeError("history must be a dict")
    unknown = set(history.keys()) - _HISTORY_KEYS
    if unknown:
        raise ValueError(f"unknown history keys: {sorted(map(str, unknown))!r}")
    return {
        "exam_outcomes": history.get("exam_outcomes", []),
        "design_revisions": _require_int_min(
            history.get("design_revisions", 0), "history.design_revisions", 0
        ),
        "builder_attempts": _require_int_min(
            history.get("builder_attempts", 0), "history.builder_attempts", 0
        ),
        "guard_events": history.get("guard_events", []),
        "complexity_snapshots": history.get("complexity_snapshots", []),
    }


def _count_trailing_failures(outcomes: Any) -> int:
    if not isinstance(outcomes, list):
        raise TypeError("history.exam_outcomes must be a list")
    streak = 0
    for idx, item in enumerate(outcomes):
        outcome = _require_str_in(item, _VALID_EXAM_OUTCOMES, f"exam_outcomes[{idx}]")
        streak = 0 if outcome == "pass" else streak + 1
    return streak


def _make_signal(
    signal: str, actual: int, threshold: int, hit_severity: str
) -> dict[str, Any]:
    triggered = actual >= threshold
    severity = hit_severity if triggered else "none"
    return {
        "signal": signal, "triggered": triggered,
        "actual": actual, "threshold": threshold, "severity": severity,
    }


def _parse_complexity_snapshot(snap: Any, idx: int) -> tuple[int, bool]:
    if not isinstance(snap, dict):
        raise TypeError(f"complexity_snapshots[{idx}] must be a dict")
    max_cc = _require_int_min(snap.get("max_cc"), f"complexity_snapshots[{idx}].max_cc", 0)
    passed = _require_bool(snap.get("passed", True), f"complexity_snapshots[{idx}].passed")
    return (max_cc, passed)


def _evaluate_complexity_drift(snapshots: Any, threshold: int) -> dict[str, Any]:
    if not isinstance(snapshots, list):
        raise TypeError("history.complexity_snapshots must be a list")
    parsed = [_parse_complexity_snapshot(snap, idx) for idx, snap in enumerate(snapshots)]
    delta = max(0, parsed[-1][0] - parsed[0][0]) if parsed else 0
    if any(not passed for _, passed in parsed):
        return {
            "signal": "complexity_drift", "triggered": True,
            "actual": delta, "threshold": threshold, "severity": "escalate",
        }
    return _make_signal("complexity_drift", delta, threshold, "warn")


def _validate_drift_report(drift_report: Any) -> str:
    if drift_report is None:
        return "none"
    if not isinstance(drift_report, dict):
        raise TypeError("drift_report must be a dict")
    _require_bool(drift_report.get("drift_detected"), "drift_report.drift_detected")
    severity = _require_str_in(
        drift_report.get("overall_severity"),
        frozenset(SEVERITY_LEVELS),
        "drift_report.overall_severity",
    )
    triggered = drift_report.get("triggered_signals")
    if not isinstance(triggered, list):
        raise TypeError("drift_report.triggered_signals must be a list")
    for idx, sig in enumerate(triggered):
        require_non_empty_str(sig, f"drift_report.triggered_signals[{idx}]")
    return severity


def _validate_attribution(attribution: Any) -> dict[str, Any] | None:
    if attribution is None:
        return None
    if not isinstance(attribution, dict):
        raise TypeError("attribution must be a dict")
    for key in _ATTRIBUTION_REQUIRED_KEYS:
        if key not in attribution:
            raise ValueError(f"attribution missing required key: {key!r}")
    _require_bool(attribution["passed"], "attribution.passed")
    _require_str_in(
        attribution["category"],
        kp_exam_attrib_core.ATTRIBUTION_CATEGORIES,
        "attribution.category",
    )
    _require_str_in(
        attribution["blame_role"],
        kp_exam_attrib_core.BLAME_ROLES,
        "attribution.blame_role",
    )
    require_non_empty_str(attribution["next_action"], "attribution.next_action")
    return attribution


def _collect_decision_reasons(decision_gate: dict[str, Any]) -> list[str]:
    reasons = [f"decision_open:{did}" for did in decision_gate["open_ids"]]
    reasons.extend(f"decision_stale:{did}" for did in decision_gate["stale_ids"])
    return reasons


def _collect_blocking_reasons(
    stage: str,
    severity: str,
    decision_gate: dict[str, Any],
    attribution: dict[str, Any] | None,
) -> list[str]:
    if stage == "sealed":
        return []
    reasons: list[str] = []
    if stage == "halted":
        reasons.append("unit_halted")
    if severity in {"halt", "escalate"}:
        reasons.append(f"drift_{severity}")
    reasons.extend(_collect_decision_reasons(decision_gate))
    if attribution is not None and not attribution["passed"]:
        reasons.append(f"exam_{attribution['category']}")
    return reasons


def _select_blocked_action(
    severity: str,
    decision_gate: dict[str, Any],
    attribution: dict[str, Any] | None,
) -> tuple[str, str, str] | None:
    if severity == "escalate":
        return ("blocked", "human", "human_triage_drift_escalation")
    if decision_gate["blocked"]:
        return ("blocked", "human", "resolve_open_or_stale_decisions")
    if attribution is not None and not attribution["passed"]:
        role = _BLAME_TO_TARGET_ROLE[attribution["blame_role"]]
        return ("blocked", role, attribution["next_action"].strip())
    return None


def _select_progression_action(stage: str, ready_to_seal: bool) -> tuple[str, str, str]:
    if stage in _STAGE_PROGRESSION:
        role, action = _STAGE_PROGRESSION[stage]
        return ("in_progress", role, action)
    if ready_to_seal:
        return ("in_progress", "human", "seal_unit_manifest")
    return ("in_progress", "auditor", "run_kp4_acceptance_verify")


def _select_status_and_action(
    stage_info: dict[str, Any],
    severity: str,
    decision_gate: dict[str, Any],
    attribution: dict[str, Any] | None,
) -> tuple[str, str, str]:
    stage = stage_info["stage"]
    if stage == "sealed":
        return ("sealed", "none", "none")
    if stage == "halted" or severity == "halt":
        return ("halted", "human", "human_review_and_recovery")
    blocked = _select_blocked_action(severity, decision_gate, attribution)
    if blocked is not None:
        return blocked
    return _select_progression_action(stage, stage_info["ready_to_seal"])


def _build_envelope_scopes(
    history: Any, decisions: Any, attribution: Any
) -> tuple[list[str], list[dict[str, str]]]:
    checked = ["unit_stage"]
    unchecked: list[dict[str, str]] = []
    for value, checked_name, unchecked_name in (
        (history, "drift_signals", "drift_history"),
        (decisions, "decision_ledger", "decision_ledger"),
        (attribution, "exam_attribution", "exam_attribution"),
    ):
        if value is None:
            unchecked.append({"item": unchecked_name, "reason": "not_provided"})
        else:
            checked.append(checked_name)
    return (checked, unchecked)


def _build_envelope_findings(
    unit: str, rec: dict[str, Any], drift_report: dict[str, Any] | None
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if rec["status"] in {"blocked", "halted"}:
        st, stg, role = rec["status"], rec["stage"], rec["target_role"]
        ev = {"unit": unit, "stage": stg, "status": st, "target_role": role, "next_action": rec["next_action"], "blocking_reasons": list(rec["blocking_reasons"])}
        findings.append({"logical_id": f"{unit}:status:{st}", "summary": f"{unit} is {st} at stage {stg} (target: {role})", "evidence": ev, "confirmed_by": "rule", "status": "open"})
    for sig in drift_report["signals"] if drift_report is not None else []:
        if sig["triggered"]:
            ev = {"unit": unit, "signal": sig["signal"], "actual": sig["actual"], "threshold": sig["threshold"], "severity": sig["severity"]}
            findings.append({"logical_id": f"{unit}:drift:{sig['signal']}", "summary": f"{unit} triggered drift signal '{sig['signal']}' ({sig['severity']})", "evidence": ev, "confirmed_by": "rule", "status": "open"})
    return findings


def validate_stage_transition(current_stage: Any, target_stage: Any) -> dict[str, Any]:
    curr = _require_str_in(current_stage, VALID_STAGES, "current_stage")
    tgt = _require_str_in(target_stage, VALID_STAGES, "target_stage")
    allowed_set = STAGE_TRANSITIONS[curr]
    if curr == tgt:
        allowed, reason = False, "same_stage"
    elif tgt in allowed_set:
        allowed, reason = True, "allowed"
    elif curr == "sealed":
        allowed, reason = False, "sealed_is_terminal"
    else:
        allowed, reason = False, "invalid_transition"
    return {
        "current_stage": curr, "target_stage": tgt,
        "allowed": allowed, "reason": reason,
        "allowed_targets": sorted(allowed_set),
    }


def resolve_unit_stage(gates: Any) -> dict[str, Any]:
    normalized = _normalize_gates(gates)
    _validate_gate_monotonicity(normalized)
    stage, next_gate = "kp1_prep", "kp1_ready"
    for gate_key, resolved_stage, resolved_next in _STAGE_RULES:
        if normalized[gate_key]:
            stage, next_gate = resolved_stage, resolved_next
            break
    ready_to_seal = (
        normalized["kp4_passed"]
        and not normalized["manifest_sealed"]
        and not normalized["halted"]
    )
    return {
        "stage": stage, "next_gate": next_gate,
        "gates": normalized, "ready_to_seal": ready_to_seal,
    }


def detect_drift_signals(
    history: Any, thresholds: Any = None, guard_count_mode: Any = "consecutive"
) -> dict[str, Any]:
    clean, cfg = _validate_history(history), _resolve_thresholds(thresholds)
    guard_summary = guard_scope_core.evaluate_guard_strikes(
        clean["guard_events"], warn_threshold=cfg["guard_warn"],
        escalate_threshold=cfg["guard_escalate"], halt_threshold=cfg["guard_halt"],
        count_mode=guard_count_mode,
    )
    g_lvl = guard_summary["level"]
    guard_sig = {
        "signal": "guard_strikes", "triggered": g_lvl != "clear",
        "actual": guard_summary["effective_strikes"], "threshold": cfg["guard_warn"],
        "severity": "none" if g_lvl == "clear" else g_lvl,
    }
    signals = [
        _make_signal("consecutive_failures", _count_trailing_failures(clean["exam_outcomes"]), cfg["consecutive_failures"], "escalate"),
        _make_signal("design_churn", clean["design_revisions"], cfg["design_churn"], "escalate"),
        _make_signal("builder_resubmits", clean["builder_attempts"], cfg["builder_resubmits"], "warn"),
        guard_sig,
        _evaluate_complexity_drift(clean["complexity_snapshots"], cfg["complexity_drift_delta"]),
    ]
    triggered = [s["signal"] for s in signals if s["triggered"]]
    overall = max((s["severity"] for s in signals), key=lambda sev: SEVERITY_RANK[sev])
    return {"signals": signals, "drift_detected": bool(triggered), "overall_severity": overall, "triggered_signals": triggered, "guard_summary": guard_summary}


def recommend_next_step(
    gates: Any, drift_report: Any = None, decisions: Any = None, attribution: Any = None
) -> dict[str, Any]:
    stage_info = resolve_unit_stage(gates)
    severity = _validate_drift_report(drift_report)
    decision_gate = (
        {"blocked": False, "open_ids": [], "stale_ids": [], "signed_ids": []}
        if decisions is None
        else decision_ledger_core.evaluate_blocking_gate(decisions)
    )
    clean_attrib = _validate_attribution(attribution)
    status, target_role, next_action = _select_status_and_action(
        stage_info, severity, decision_gate, clean_attrib
    )
    blocking_reasons = _collect_blocking_reasons(
        stage_info["stage"], severity, decision_gate, clean_attrib
    )
    return {
        "stage": stage_info["stage"], "status": status, "target_role": target_role,
        "next_action": next_action, "blocking_reasons": blocking_reasons,
        "drift_severity": severity, "decision_gate": decision_gate,
    }


def build_status_envelope(
    unit: Any, gates: Any, history: Any = None, thresholds: Any = None,
    decisions: Any = None, attribution: Any = None,
    guard_count_mode: Any = "consecutive", schema_version: Any = DEFAULT_SCHEMA_VERSION,
) -> dict[str, Any]:
    clean_unit = require_non_empty_str(unit, "unit")
    drift_report = (
        None if history is None
        else detect_drift_signals(history, thresholds=thresholds, guard_count_mode=guard_count_mode)
    )
    rec = recommend_next_step(gates, drift_report=drift_report, decisions=decisions, attribution=attribution)
    checked, unchecked = _build_envelope_scopes(history, decisions, attribution)
    findings = _build_envelope_findings(clean_unit, rec, drift_report)
    envelope = normalize_envelope(ENVELOPE_SOURCE, schema_version, checked, unchecked, findings)
    return {
        "unit": clean_unit, "stage": rec["stage"], "status": rec["status"],
        "target_role": rec["target_role"], "next_action": rec["next_action"],
        "blocking_reasons": rec["blocking_reasons"], "drift": drift_report,
        "recommendation": rec, "envelope": envelope,
    }
