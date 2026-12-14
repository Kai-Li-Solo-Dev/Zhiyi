# Unit Spec: `status_drift_core`

- **Unit**: `status_drift_core` (Layer 2 — Workflow Core, `#14` in DAG, final System Core unit)
- **Language**: Python 3.11+ (stdlib only, zero file/network/subprocess/env I/O)
- **Direct Dependencies**:
  - `zhiyi/core/fact_envelope_core.py` (`normalize_envelope`, `require_non_empty_str`)
  - `zhiyi/core/decision_ledger_core.py` (`evaluate_blocking_gate`)
  - `zhiyi/core/guard_scope_core.py` (`evaluate_guard_strikes`)
  - `zhiyi/core/kp_exam_attrib_core.py` (`ATTRIBUTION_CATEGORIES`, `BLAME_ROLES`)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal

Provide pure, deterministic, zero-I/O primitives for Zhiyi unit lifecycle state management, deterministic 5-signal drift detection, and integrated unit status synthesis emitted as a `FactEnvelope`:
1. **Unit Lifecycle State Machine**: validate stage transitions across the 7 canonical unit stages (`"init"`, `"kp1_prep"`, `"kp2_design"`, `"kp3_build"`, `"kp4_verify"`, `"sealed"`, `"halted"`) and deterministically resolve the current unit stage from explicit monotonic gate booleans (`kp1_ready`, `kp2_audited`, `kp3_passed`, `kp4_passed`, `manifest_sealed`, `halted`).
2. **Deterministic Drift Signal Detection**: detect 5 drift signals (`consecutive_failures`, `design_churn`, `builder_resubmits`, `guard_strikes`, `complexity_drift`) from structured unit history with configurable positive-int thresholds, delegating `guard_strikes` directly to `guard_scope_core.evaluate_guard_strikes`.
3. **Unit Status Synthesis & `FactEnvelope` Emission**: combine resolved stage, drift severity, open/stale decision blocking (`decision_ledger_core.evaluate_blocking_gate`), and latest exam attribution (`kp_exam_attrib_core.attribute_exam_outcome`) into a deterministic status, target role, next action, and blocking reasons list, wrapped into a normalized `FactEnvelope` via `fact_envelope_core.normalize_envelope`.

## Numbered Requirements

- **SPEC-SDR-01 (Unit Lifecycle Stage Transition Validation)**:
  - Canonical stages are `UNIT_STAGES = ("init", "kp1_prep", "kp2_design", "kp3_build", "kp4_verify", "sealed", "halted")` with `VALID_STAGES = frozenset(UNIT_STAGES)`.
  - Allowed directed transitions (`STAGE_TRANSITIONS`):
    - `"init"` -> `{"kp1_prep", "halted"}`
    - `"kp1_prep"` -> `{"kp2_design", "halted"}`
    - `"kp2_design"` -> `{"kp1_prep", "kp3_build", "halted"}`
    - `"kp3_build"` -> `{"kp2_design", "kp4_verify", "halted"}`
    - `"kp4_verify"` -> `{"kp2_design", "kp3_build", "sealed", "halted"}`
    - `"sealed"` -> `frozenset()` (terminal, immutable)
    - `"halted"` -> `{"kp1_prep", "kp2_design", "kp3_build"}` (human recovery to an active build/design/prep stage; cannot jump directly to `"kp4_verify"` or `"sealed"`).
  - `validate_stage_transition(current_stage, target_stage)` MUST reject non-`str` inputs with `TypeError` and stages outside `VALID_STAGES` with `ValueError`.
  - Returns `{"current_stage": str, "target_stage": str, "allowed": bool, "reason": str, "allowed_targets": list[str]}` where `allowed_targets` is sorted and `reason` is:
    - `"same_stage"` (`allowed=False`) when `current_stage == target_stage`
    - `"allowed"` (`allowed=True`) when `target_stage in STAGE_TRANSITIONS[current_stage]`
    - `"sealed_is_terminal"` (`allowed=False`) when `current_stage == "sealed"` and `current_stage != target_stage`
    - `"invalid_transition"` (`allowed=False`) otherwise.

- **SPEC-SDR-02 (Deterministic Unit Stage Resolution)**:
  - `resolve_unit_stage(gates)` MUST accept a `dict` (`TypeError` otherwise) containing any subset of the 6 explicit gate boolean keys `("kp1_ready", "kp2_audited", "kp3_passed", "kp4_passed", "manifest_sealed", "halted")`.
  - Unknown keys MUST raise `ValueError`. Omitted keys default to `False`. Any non-`bool` value (including `int` `0`/`1`) MUST raise `TypeError`.
  - Fail-closed monotonicity & consistency enforcement:
    - Chain `kp1_ready -> kp2_audited -> kp3_passed -> kp4_passed -> manifest_sealed`: if a downstream gate is `True` while its immediate prerequisite is `False`, MUST raise `ValueError`.
    - If both `manifest_sealed` and `halted` are `True`, MUST raise `ValueError`.
  - Deterministic stage & `next_gate` resolution (checked in priority order):
    1. `halted=True` -> `stage="halted"`, `next_gate="human_recovery"`
    2. `manifest_sealed=True` -> `stage="sealed"`, `next_gate="none"`
    3. `kp4_passed=True` -> `stage="kp4_verify"`, `next_gate="manifest_sealed"`
    4. `kp3_passed=True` -> `stage="kp4_verify"`, `next_gate="kp4_passed"`
    5. `kp2_audited=True` -> `stage="kp3_build"`, `next_gate="kp3_passed"`
    6. `kp1_ready=True` -> `stage="kp2_design"`, `next_gate="kp2_audited"`
    7. All `False` -> `stage="kp1_prep"`, `next_gate="kp1_ready"`
  - Returns `{"stage": str, "next_gate": str, "gates": dict[str, bool], "ready_to_seal": bool}` where `gates` contains all 6 canonical boolean keys and `ready_to_seal = (kp4_passed and not manifest_sealed and not halted)`.

- **SPEC-SDR-03 (Deterministic 5-Signal Drift Detection)**:
  - `detect_drift_signals(history, thresholds=None, guard_count_mode="consecutive")` validates `history` as a `dict` (`TypeError` otherwise) with allowed optional keys `{"exam_outcomes", "design_revisions", "builder_attempts", "guard_events", "complexity_snapshots"}` (unknown key -> `ValueError`).
  - `thresholds` MUST be `None` or a `dict` (`TypeError` otherwise) overriding any subset of `DEFAULT_DRIFT_THRESHOLDS = {"consecutive_failures": 3, "design_churn": 3, "builder_resubmits": 3, "guard_warn": 1, "guard_escalate": 2, "guard_halt": 3, "complexity_drift_delta": 2}`. Unknown keys raise `ValueError`; non-`int` or `bool` values raise `TypeError`; values `< 1` raise `ValueError`.
  - Evaluates the 5 signals in canonical `DRIFT_SIGNALS` order, each returning `{"signal": str, "triggered": bool, "actual": int, "threshold": int, "severity": str}`:
    1. `consecutive_failures`: `exam_outcomes` (default `[]`, `list[str]` in `{"pass", "fail", "error"}`; non-list or non-str item -> `TypeError`; invalid value -> `ValueError`). Counts trailing `"fail"`/`"error"` entries since the last `"pass"`. Triggered when `actual >= threshold` with severity `"escalate"` (else `"none"`).
    2. `design_churn`: `design_revisions` (default `0`, exact `int >= 0`; non-int/bool -> `TypeError`; `< 0` -> `ValueError`). Triggered when `actual >= threshold` with severity `"escalate"` (else `"none"`).
    3. `builder_resubmits`: `builder_attempts` (default `0`, exact `int >= 0`; non-int/bool -> `TypeError`; `< 0` -> `ValueError`). Triggered when `actual >= threshold` with severity `"warn"` (else `"none"`).
    4. `guard_strikes`: delegates `guard_events` (default `[]`) directly to `guard_scope_core.evaluate_guard_strikes(guard_events, warn_threshold=guard_warn, escalate_threshold=guard_escalate, halt_threshold=guard_halt, count_mode=guard_count_mode)` (propagating its `TypeError`/`ValueError` checks). `actual = guard_summary["effective_strikes"]`, `threshold = guard_warn`, `triggered = (guard_summary["level"] != "clear")`, `severity = "none" if level == "clear" else level`.
    5. `complexity_drift`: `complexity_snapshots` (default `[]`, `list[dict]`; non-list or non-dict item -> `TypeError`). Each snapshot requires `"max_cc"` (exact `int >= 0`) and optional `"passed"` (`bool`, default `True`). `delta = max(0, last.max_cc - first.max_cc)` if non-empty else `0`. If any snapshot has `passed is False`: `triggered=True, severity="escalate", actual=delta`. Else if `delta >= complexity_drift_delta`: `triggered=True, severity="warn", actual=delta`. Else `triggered=False, severity="none", actual=delta`.
  - Computes `triggered_signals = [s["signal"] for s in signals if s["triggered"]]`, `drift_detected = bool(triggered_signals)`, and `overall_severity` as the maximum severity across all 5 signals using `SEVERITY_RANK = {"none": 0, "warn": 1, "escalate": 2, "halt": 3}`.
  - Returns `{"signals": list[dict], "drift_detected": bool, "overall_severity": str, "triggered_signals": list[str], "guard_summary": dict}`.

- **SPEC-SDR-04 (Integrated Next-Step Recommendation)**:
  - `recommend_next_step(gates, drift_report=None, decisions=None, attribution=None)` integrates:
    - Stage resolution via `resolve_unit_stage(gates)`.
    - Optional `drift_report`: if not `None`, MUST be a `dict` (`TypeError` otherwise) with `bool` `"drift_detected"` (`TypeError`), `"overall_severity"` in `SEVERITY_LEVELS` (`TypeError`/`ValueError`), and `list` of non-empty string `"triggered_signals"` (`TypeError`/`ValueError`).
    - Optional `decisions`: if not `None`, evaluated directly via `decision_ledger_core.evaluate_blocking_gate(decisions)` (propagating its `ValueError` on invalid entries). If `None`, defaults to `{"blocked": False, "open_ids": [], "stale_ids": [], "signed_ids": []}`.
    - Optional `attribution`: if not `None`, MUST be a `dict` (`TypeError` otherwise) containing keys `("passed", "category", "blame_role", "next_action")` (`ValueError` if missing), with `bool` `"passed"` (`TypeError`), `"category"` in `kp_exam_attrib_core.ATTRIBUTION_CATEGORIES`, `"blame_role"` in `kp_exam_attrib_core.BLAME_ROLES`, and non-empty string `"next_action"`.
  - Deterministic status / role / action precedence:
    1. `stage == "sealed"` -> `status="sealed"`, `target_role="none"`, `next_action="none"`, `blocking_reasons=[]`.
    2. `stage == "halted"` OR `drift_severity == "halt"` -> `status="halted"`, `target_role="human"`, `next_action="human_review_and_recovery"`.
    3. `drift_severity == "escalate"` -> `status="blocked"`, `target_role="human"`, `next_action="human_triage_drift_escalation"`.
    4. `decision_gate["blocked"]` is `True` -> `status="blocked"`, `target_role="human"`, `next_action="resolve_open_or_stale_decisions"`.
    5. `attribution is not None and not attribution["passed"]` -> `status="blocked"`, `target_role` mapped from `attribution["blame_role"]` (`"code_builder" -> "code_builder"`, `"architect" -> "architect"`, `"maintainer" -> "human"`, `"none" -> "architect"`), `next_action = attribution["next_action"].strip()`.
    6. Otherwise -> `status="in_progress"` with stage-driven progression:
       - `"kp1_prep"` -> `("architect", "complete_kp1_prep")`
       - `"kp2_design"` -> `("auditor", "run_kp2_design_audit")`
       - `"kp3_build"` -> `("code_builder", "implement_unit_and_run_kp3")`
       - `"kp4_verify"` with `ready_to_seal=True` -> `("human", "seal_unit_manifest")`
       - `"kp4_verify"` with `ready_to_seal=False` -> `("auditor", "run_kp4_acceptance_verify")`
  - `blocking_reasons` (empty when `stage == "sealed"`; otherwise collected in deterministic order):
    - `"unit_halted"` if `stage == "halted"`
    - `f"drift_{drift_severity}"` if `drift_severity in {"halt", "escalate"}`
    - `f"decision_open:{did}"` for each `did` in `decision_gate["open_ids"]`
    - `f"decision_stale:{did}"` for each `did` in `decision_gate["stale_ids"]`
    - `f"exam_{attribution['category']}"` if `attribution is not None and not attribution["passed"]`
  - Returns `{"stage": str, "status": str, "target_role": str, "next_action": str, "blocking_reasons": list[str], "drift_severity": str, "decision_gate": dict}`.

- **SPEC-SDR-05 (Status `FactEnvelope` Synthesis)**:
  - `build_status_envelope(unit, gates, history=None, thresholds=None, decisions=None, attribution=None, guard_count_mode="consecutive", schema_version=DEFAULT_SCHEMA_VERSION)` validates `unit` via `fact_envelope_core.require_non_empty_str(unit, "unit")`.
  - If `history is not None`, computes `drift_report = detect_drift_signals(history, thresholds=thresholds, guard_count_mode=guard_count_mode)`; else `drift_report = None`.
  - Computes `recommendation = recommend_next_step(gates, drift_report=drift_report, decisions=decisions, attribution=attribution)`.
  - Builds scopes deterministically:
    - `checked_scope` always includes `"unit_stage"`, plus `"drift_signals"` (if `history is not None`), `"decision_ledger"` (if `decisions is not None`), `"exam_attribution"` (if `attribution is not None`).
    - `unchecked_scope` records `{"item": "drift_history", "reason": "not_provided"}`, `{"item": "decision_ledger", "reason": "not_provided"}`, and/or `{"item": "exam_attribution", "reason": "not_provided"}` for each omitted optional input.
  - Builds findings (all with `confirmed_by="rule"`, `status="open"`):
    - If `recommendation["status"] in {"blocked", "halted"}`: appends status finding with `logical_id=f"{unit}:status:{status}"`, `summary=f"{unit} is {status} at stage {stage} (target: {target_role})"`, and `evidence={"unit", "stage", "status", "target_role", "next_action", "blocking_reasons"}`.
    - For each triggered signal in `drift_report["signals"]` (in canonical `DRIFT_SIGNALS` order): appends drift finding with `logical_id=f"{unit}:drift:{sig['signal']}"`, `summary=f"{unit} triggered drift signal '{sig['signal']}' ({sig['severity']})"`, and `evidence={"unit", "signal", "actual", "threshold", "severity"}`.
  - Wraps findings via `fact_envelope_core.normalize_envelope(ENVELOPE_SOURCE, schema_version, checked_scope, unchecked_scope, findings)`.
  - Returns `{"unit": str, "stage": str, "status": str, "target_role": str, "next_action": str, "blocking_reasons": list[str], "drift": dict | None, "recommendation": dict, "envelope": dict}`.
