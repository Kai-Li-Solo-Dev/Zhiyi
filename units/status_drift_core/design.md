# Unit Design: `status_drift_core`

- **Unit**: `status_drift_core` (Layer 2 — Workflow Core, `#14` in DAG, final System Core unit)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib + direct Layer-0/1/2 dependencies only, zero I/O)**:
  - `from typing import Any`
  - `from zhiyi.core import decision_ledger_core, guard_scope_core, kp_exam_attrib_core`
  - `from zhiyi.core.fact_envelope_core import normalize_envelope, require_non_empty_str`
- **Complexity Budget (strict)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function (all 25 locked functions verified via `complexity_core.analyze_code` within `CC <= 6`, `nesting <= 2`, `lines <= 21`)
- **Function Count**: 5 public functions + 20 internal helpers = **25 total functions**

## 1. Module Constants (Exact Lock)

| Constant | Value / Definition | Purpose |
| --- | --- | --- |
| `ENVELOPE_SOURCE` | `"status_drift_core"` | Canonical `FactEnvelope.source` emitted by `build_status_envelope` (SPEC-SDR-05) |
| `DEFAULT_SCHEMA_VERSION` | `"1.0.0"` | Default `FactEnvelope.schema_version` (SPEC-SDR-05) |
| `UNIT_STAGES` | `("init", "kp1_prep", "kp2_design", "kp3_build", "kp4_verify", "sealed", "halted")` | Ordered tuple of canonical unit lifecycle stages (SPEC-SDR-01) |
| `VALID_STAGES` | `frozenset(UNIT_STAGES)` | Membership check set for valid unit stages (SPEC-SDR-01) |
| `STAGE_TRANSITIONS` | `{"init": frozenset({"kp1_prep", "halted"}), "kp1_prep": frozenset({"kp2_design", "halted"}), "kp2_design": frozenset({"kp1_prep", "kp3_build", "halted"}), "kp3_build": frozenset({"kp2_design", "kp4_verify", "halted"}), "kp4_verify": frozenset({"kp2_design", "kp3_build", "sealed", "halted"}), "sealed": frozenset(), "halted": frozenset({"kp1_prep", "kp2_design", "kp3_build"})}` | Directed stage transition adjacency map (SPEC-SDR-01) |
| `DRIFT_SIGNALS` | `("consecutive_failures", "design_churn", "builder_resubmits", "guard_strikes", "complexity_drift")` | Canonical ordered tuple of the 5 drift signals (SPEC-SDR-03) |
| `SEVERITY_LEVELS` | `("none", "warn", "escalate", "halt")` | Ordered tuple of drift severity levels (SPEC-SDR-03) |
| `SEVERITY_RANK` | `{"none": 0, "warn": 1, "escalate": 2, "halt": 3}` | Numeric severity ordering for `overall_severity` (SPEC-SDR-03) |
| `UNIT_STATUSES` | `frozenset({"sealed", "blocked", "halted", "in_progress"})` | Closed set of synthesized unit statuses (SPEC-SDR-04) |
| `TARGET_ROLES` | `frozenset({"human", "architect", "auditor", "code_builder", "none"})` | Closed set of recommended target roles (SPEC-SDR-04) |
| `DEFAULT_DRIFT_THRESHOLDS` | `{"consecutive_failures": 3, "design_churn": 3, "builder_resubmits": 3, "guard_warn": 1, "guard_escalate": 2, "guard_halt": 3, "complexity_drift_delta": 2}` | Default positive-int drift thresholds (SPEC-SDR-03) |
| `_GATE_BOOL_KEYS` | `("kp1_ready", "kp2_audited", "kp3_passed", "kp4_passed", "manifest_sealed", "halted")` | Exact allowed keys for `gates` dict (SPEC-SDR-02) |
| `_GATE_CHAIN` | `(("kp1_ready", "kp2_audited"), ("kp2_audited", "kp3_passed"), ("kp3_passed", "kp4_passed"), ("kp4_passed", "manifest_sealed"))` | Monotonic prerequisite pairs for gate validation (SPEC-SDR-02) |
| `_STAGE_RULES` | `(("halted", "halted", "human_recovery"), ("manifest_sealed", "sealed", "none"), ("kp4_passed", "kp4_verify", "manifest_sealed"), ("kp3_passed", "kp4_verify", "kp4_passed"), ("kp2_audited", "kp3_build", "kp3_passed"), ("kp1_ready", "kp2_design", "kp2_audited"))` | Priority-ordered `(gate_key, stage, next_gate)` resolution table (SPEC-SDR-02) |
| `_HISTORY_KEYS` | `frozenset({"exam_outcomes", "design_revisions", "builder_attempts", "guard_events", "complexity_snapshots"})` | Exact allowed keys in `history` dict (SPEC-SDR-03) |
| `_VALID_EXAM_OUTCOMES` | `frozenset({"pass", "fail", "error"})` | Allowed string values in `history["exam_outcomes"]` (SPEC-SDR-03) |
| `_ATTRIBUTION_REQUIRED_KEYS` | `("passed", "category", "blame_role", "next_action")` | Required keys in `attribution` dict (SPEC-SDR-04) |
| `_BLAME_TO_TARGET_ROLE` | `{"code_builder": "code_builder", "architect": "architect", "maintainer": "human", "none": "architect"}` | Deterministic mapping from `kp_exam_attrib_core` blame role to `TARGET_ROLES` (SPEC-SDR-04) |
| `_STAGE_PROGRESSION` | `{"kp1_prep": ("architect", "complete_kp1_prep"), "kp2_design": ("auditor", "run_kp2_design_audit"), "kp3_build": ("code_builder", "implement_unit_and_run_kp3")}` | Default `(target_role, next_action)` for non-KP4 active stages (SPEC-SDR-04) |

## 2. Locked Public API (5 Functions)

| # | Function | Signature | Spec | Verified CC / Nesting / Lines | Contract Summary |
| --- | --- | --- | --- | --- | --- |
| 1 | `validate_stage_transition` | `(current_stage: Any, target_stage: Any) -> dict[str, Any]` | SPEC-SDR-01 | `4 / 1 / 13` | Validates `current_stage` and `target_stage` via `_require_str_in(..., VALID_STAGES, ...)`, looks up `STAGE_TRANSITIONS[curr]`, evaluates exact 4-way precedence (`curr == tgt` -> `(False, "same_stage")`; `tgt in allowed_set` -> `(True, "allowed")`; `curr == "sealed"` -> `(False, "sealed_is_terminal")`; else `(False, "invalid_transition")`), and returns transition dict with sorted `allowed_targets`. |
| 2 | `resolve_unit_stage` | `(gates: Any) -> dict[str, Any]` | SPEC-SDR-02 | `5 / 2 / 10` | Normalizes `gates` via `_normalize_gates`, enforces monotonic progression and `not (manifest_sealed and halted)` via `_validate_gate_monotonicity`, resolves `(stage, next_gate)` by scanning `_STAGE_RULES` (defaulting to `("kp1_prep", "kp1_ready")`), computes `ready_to_seal = gates["kp4_passed"] and not gates["manifest_sealed"] and not gates["halted"]`, and returns stage resolution dict. |
| 3 | `detect_drift_signals` | `(history: Any, thresholds: Any = None, guard_count_mode: Any = "consecutive") -> dict[str, Any]` | SPEC-SDR-03 | `5 / 0 / 21` | Validates `history` (`_validate_history`) and `thresholds` (`_resolve_thresholds`), calls `guard_scope_core.evaluate_guard_strikes(guard_events, warn_threshold=cfg["guard_warn"], escalate_threshold=cfg["guard_escalate"], halt_threshold=cfg["guard_halt"], count_mode=guard_count_mode)`, builds all 5 signals in `DRIFT_SIGNALS` order with exact per-signal `hit_severity` (`consecutive_failures`: `"escalate"`, `design_churn`: `"escalate"`, `builder_resubmits`: `"warn"`, `guard_strikes`: mapped from `guard_summary["level"]`, `complexity_drift`: `_evaluate_complexity_drift`), computes `triggered_signals = [s["signal"] for s in signals if s["triggered"]]` (canonical `DRIFT_SIGNALS` order, NOT alphabetical), `drift_detected`, and max `overall_severity` via `SEVERITY_RANK`. |
| 4 | `recommend_next_step` | `(gates: Any, drift_report: Any = None, decisions: Any = None, attribution: Any = None) -> dict[str, Any]` | SPEC-SDR-04 | `2 / 0 / 10` | Resolves stage (`resolve_unit_stage`), validates optional `drift_report` (`_validate_drift_report`), evaluates optional `decisions` (`decision_ledger_core.evaluate_blocking_gate`), validates optional `attribution` (`_validate_attribution`), selects `(status, target_role, next_action)` via `_select_status_and_action`, collects `blocking_reasons` via `_collect_blocking_reasons`, and returns recommendation dict. |
| 5 | `build_status_envelope` | `(unit: Any, gates: Any, history: Any = None, thresholds: Any = None, decisions: Any = None, attribution: Any = None, guard_count_mode: Any = "consecutive", schema_version: Any = DEFAULT_SCHEMA_VERSION) -> dict[str, Any]` | SPEC-SDR-05 | `2 / 0 / 11` | Computes stripped `clean_unit = require_non_empty_str(unit, "unit")` and uses it for `"unit"` and all finding strings/evidence; optionally computes `drift_report` (`detect_drift_signals`), computes `recommendation` (`recommend_next_step`), builds `(checked_scope, unchecked_scope)` (`_build_envelope_scopes`) and `findings` (`_build_envelope_findings`), wraps into `FactEnvelope` via `normalize_envelope(ENVELOPE_SOURCE, schema_version, checked, unchecked, findings)`, and returns synthesized status envelope dict. |

## 3. Locked Internal Helpers (20 Helpers)

| # | Helper | Signature | Verified CC / Nesting / Lines | Responsibility |
| --- | --- | --- | --- | --- |
| 1 | `_require_bool` | `(value: Any, field_name: str) -> bool` | `2 / 1 / 4` | Strict `type(value) is not bool` guard raising `TypeError`. |
| 2 | `_require_int_min` | `(value: Any, field_name: str, minimum: int) -> int` | `3 / 1 / 6` | Strict `type(value) is not int` guard (`TypeError`, rejecting `bool`) and `value < minimum` guard (`ValueError`). |
| 3 | `_require_str_in` | `(value: Any, allowed: frozenset[str], field_name: str) -> str` | `3 / 1 / 6` | Validates `isinstance(value, str)` (`TypeError`) and membership in `allowed` (`ValueError`). |
| 4 | `_normalize_gates` | `(gates: Any) -> dict[str, bool]` | `5 / 2 / 7` | Rejects non-`dict` (`TypeError`) and unknown keys (`ValueError`), validates each of `_GATE_BOOL_KEYS` via `_require_bool` (default `False`). |
| 5 | `_validate_gate_monotonicity` | `(normalized: dict[str, bool]) -> None` | `6 / 2 / 6` | Enforces `_GATE_CHAIN` prerequisites (`ValueError`) and rejects `manifest_sealed and halted` (`ValueError`). |
| 6 | `_resolve_thresholds` | `(thresholds: Any) -> dict[str, int]` | `5 / 2 / 11` | Copies `DEFAULT_DRIFT_THRESHOLDS`; if `thresholds` is provided, rejects non-`dict` (`TypeError`), unknown keys (`ValueError`), and non-positive-int values via `_require_int_min(..., 1)`. |
| 7 | `_validate_history` | `(history: Any) -> dict[str, Any]` | `4 / 2 / 13` | Rejects non-`dict` (`TypeError`) and unknown keys (`ValueError`); applies exact defaults (`exam_outcomes=[]`, `design_revisions=0`, `builder_attempts=0`, `guard_events=[]`, `complexity_snapshots=[]`) and validates `design_revisions` and `builder_attempts` via `_require_int_min(..., 0)`. |
| 8 | `_count_trailing_failures` | `(outcomes: Any) -> int` | `4 / 1 / 8` | Rejects non-`list` (`TypeError`); validates each item via `_require_str_in(..., _VALID_EXAM_OUTCOMES, ...)`; resets streak to `0` on `"pass"`, increments by `1` on `"fail"` or `"error"`. |
| 9 | `_make_signal` | `(signal: str, actual: int, threshold: int, hit_severity: str) -> dict[str, Any]` | `2 / 0 / 4` | Builds standard signal dict `{"signal": signal, "triggered": triggered, "actual": actual, "threshold": threshold, "severity": severity}` where `triggered = (actual >= threshold)` and `severity = hit_severity if triggered else "none"`. |
| 10 | `_parse_complexity_snapshot` | `(snap: Any, idx: int) -> tuple[int, bool]` | `2 / 1 / 6` | Validates snapshot dict (`TypeError`), required `max_cc` (`_require_int_min(..., 0)`), and optional `passed` (`_require_bool`, default `True`). |
| 11 | `_evaluate_complexity_drift` | `(snapshots: Any, threshold: int) -> dict[str, Any]` | `6 / 1 / 10` | Validates `snapshots` is a `list` (`TypeError`), parses items via `_parse_complexity_snapshot`, computes `delta = max(0, last_cc - first_cc)` (or `0` if empty), returns `"escalate"` (`triggered=True`, `actual=delta`, `threshold=threshold`) if any snapshot has `passed=False`, else delegates to `_make_signal("complexity_drift", delta, threshold, "warn")`. |
| 12 | `_validate_drift_report` | `(drift_report: Any) -> str` | `5 / 1 / 13` | Returns `"none"` if `None`; else validates `dict` (`TypeError`), `bool` `drift_detected`, `overall_severity` in `SEVERITY_LEVELS`, and `list` of non-empty string `triggered_signals`; returns `overall_severity`. |
| 13 | `_validate_attribution` | `(attribution: Any) -> dict[str, Any] \| None` | `5 / 2 / 13` | Returns `None` if `None`; else validates `dict` (`TypeError`), required keys `_ATTRIBUTION_REQUIRED_KEYS` (`ValueError`), `bool` `passed`, `category` in `kp_exam_attrib_core.ATTRIBUTION_CATEGORIES`, `blame_role` in `kp_exam_attrib_core.BLAME_ROLES`, and non-empty string `next_action`. |
| 14 | `_collect_decision_reasons` | `(decision_gate: dict[str, Any]) -> list[str]` | `3 / 0 / 4` | Builds `[f"decision_open:{did}" ...]` followed by `[f"decision_stale:{did}" ...]`. |
| 15 | `_collect_blocking_reasons` | `(stage: str, severity: str, decision_gate: dict[str, Any], attribution: dict[str, Any] \| None) -> list[str]` | `6 / 1 / 12` | Returns `[]` if `stage == "sealed"`; else collects `"unit_halted"`, `f"drift_{severity}"` (for `"halt"`/`"escalate"`), `_collect_decision_reasons(decision_gate)`, and `f"exam_{category}"` (if attribution failed). |
| 16 | `_select_blocked_action` | `(severity: str, decision_gate: dict[str, Any], attribution: dict[str, Any] \| None) -> tuple[str, str, str] \| None` | `5 / 1 / 10` | Applies blocked precedence: `"escalate"` drift -> `("blocked", "human", "human_triage_drift_escalation")`; `decision_gate["blocked"]` -> `("blocked", "human", "resolve_open_or_stale_decisions")`; failed attribution -> `("blocked", _BLAME_TO_TARGET_ROLE[blame_role], next_action.strip())`; else `None`. |
| 17 | `_select_progression_action` | `(stage: str, ready_to_seal: bool) -> tuple[str, str, str]` | `3 / 1 / 7` | Maps active stage to `("in_progress", role, action)` using `_STAGE_PROGRESSION` or `kp4_verify` (`ready_to_seal` -> `("in_progress", "human", "seal_unit_manifest")` else `("in_progress", "auditor", "run_kp4_acceptance_verify")`). |
| 18 | `_select_status_and_action` | `(stage_info: dict[str, Any], severity: str, decision_gate: dict[str, Any], attribution: dict[str, Any] \| None) -> tuple[str, str, str]` | `5 / 1 / 12` | Top-level precedence: `sealed` -> `("sealed", "none", "none")`; `halted` or `severity == "halt"` -> `("halted", "human", "human_review_and_recovery")`; `_select_blocked_action(...)`; else `_select_progression_action(...)`. |
| 19 | `_build_envelope_scopes` | `(history: Any, decisions: Any, attribution: Any) -> tuple[list[str], list[dict[str, str]]]` | `3 / 2 / 11` | Builds `checked_scope` (always `"unit_stage"`, plus `"drift_signals"` if `history is not None`, `"decision_ledger"` if `decisions is not None`, `"exam_attribution"` if `attribution is not None`) and `unchecked_scope` in exact order: `{"item": "drift_history", "reason": "not_provided"}`, `{"item": "decision_ledger", "reason": "not_provided"}`, `{"item": "exam_attribution", "reason": "not_provided"}` for each `None` input. |
| 20 | `_build_envelope_findings` | `(unit: str, rec: dict[str, Any], drift_report: dict[str, Any] \| None) -> list[dict[str, Any]]` | `5 / 2 / 21` | Using stripped `unit`, emits status finding first (only when `rec["status"] in {"blocked", "halted"}`), then one drift finding per triggered signal in `drift_report["signals"]` (preserving `DRIFT_SIGNALS` order). All findings set `confirmed_by="rule"`, `status="open"`, and omit `content` so `normalize_finding` hashes `summary`. |

## 4. Exact Return Schemas & Edge-Case Semantics

### `validate_stage_transition`
Exact 4-way precedence:
1. `current_stage == target_stage` -> `(False, "same_stage")`
2. `target_stage in STAGE_TRANSITIONS[current_stage]` -> `(True, "allowed")`
3. `current_stage == "sealed"` -> `(False, "sealed_is_terminal")`
4. Otherwise -> `(False, "invalid_transition")`

```python
{
    "current_stage": str,
    "target_stage": str,
    "allowed": bool,
    "reason": str,                 # "allowed" | "same_stage" | "sealed_is_terminal" | "invalid_transition"
    "allowed_targets": list[str],  # sorted allowed targets from current_stage
}
```

### `resolve_unit_stage`
Exact `ready_to_seal` formula:
`ready_to_seal = gates["kp4_passed"] and not gates["manifest_sealed"] and not gates["halted"]`

```python
{
    "stage": str,            # "kp1_prep" | "kp2_design" | "kp3_build" | "kp4_verify" | "sealed" | "halted"
    "next_gate": str,        # "kp1_ready" | "kp2_audited" | "kp3_passed" | "kp4_passed" | "manifest_sealed" | "none" | "human_recovery"
    "gates": {               # all 6 keys always present
        "kp1_ready": bool,
        "kp2_audited": bool,
        "kp3_passed": bool,
        "kp4_passed": bool,
        "manifest_sealed": bool,
        "halted": bool,
    },
    "ready_to_seal": bool,
}
```

### `detect_drift_signals`
- `history` defaults when omitted: `exam_outcomes=[]`, `design_revisions=0`, `builder_attempts=0`, `guard_events=[]`, `complexity_snapshots=[]`.
- Exact per-signal rules (emitted in canonical `DRIFT_SIGNALS` order):
  1. `consecutive_failures`: `actual = _count_trailing_failures(exam_outcomes)`, `threshold = thresholds["consecutive_failures"]`, `hit_severity = "escalate"` (`triggered = actual >= threshold`).
  2. `design_churn`: `actual = design_revisions`, `threshold = thresholds["design_churn"]`, `hit_severity = "escalate"` (`triggered = actual >= threshold`).
  3. `builder_resubmits`: `actual = builder_attempts`, `threshold = thresholds["builder_resubmits"]`, `hit_severity = "warn"` (`triggered = actual >= threshold`).
  4. `guard_strikes`: call `guard_scope_core.evaluate_guard_strikes(guard_events, warn_threshold=thresholds["guard_warn"], escalate_threshold=thresholds["guard_escalate"], halt_threshold=thresholds["guard_halt"], count_mode=guard_count_mode)`; emit `actual = guard_summary["effective_strikes"]`, `threshold = thresholds["guard_warn"]`, `triggered = (guard_summary["level"] != "clear")`, `severity = "none" if guard_summary["level"] == "clear" else guard_summary["level"]`.
  5. `complexity_drift`: `threshold = thresholds["complexity_drift_delta"]`; `delta = max(0, last_cc - first_cc)` if `complexity_snapshots` is non-empty else `0`; if any snapshot has `passed is False` -> `triggered=True, severity="escalate", actual=delta`; else `_make_signal("complexity_drift", delta, threshold, "warn")`.
- `triggered_signals = [s["signal"] for s in signals if s["triggered"]]` (canonical `DRIFT_SIGNALS` order, NOT alphabetical).

```python
{
    "signals": [             # always 5 items in DRIFT_SIGNALS order
        {"signal": str, "triggered": bool, "actual": int, "threshold": int, "severity": str},
    ],
    "drift_detected": bool,
    "overall_severity": str, # "none" | "warn" | "escalate" | "halt"
    "triggered_signals": list[str],
    "guard_summary": dict[str, Any],  # exact output of guard_scope_core.evaluate_guard_strikes
}
```

### `recommend_next_step`
```python
{
    "stage": str,
    "status": str,           # "sealed" | "blocked" | "halted" | "in_progress"
    "target_role": str,      # "human" | "architect" | "auditor" | "code_builder" | "none"
    "next_action": str,
    "blocking_reasons": list[str],
    "drift_severity": str,   # "none" | "warn" | "escalate" | "halt"
    "decision_gate": {       # exact output of decision_ledger_core.evaluate_blocking_gate (or clean default)
        "blocked": bool,
        "open_ids": list[str],
        "stale_ids": list[str],
        "signed_ids": list[str],
    },
}
```

### `build_status_envelope`
- Uses stripped `clean_unit = require_non_empty_str(unit, "unit")` for `"unit"` and every finding string/evidence value.
- Exact scope construction passed to `normalize_envelope(ENVELOPE_SOURCE, schema_version, checked_scope, unchecked_scope, findings)`:
  - `checked_scope`: always `"unit_stage"`, plus `"drift_signals"` (if `history is not None`), `"decision_ledger"` (if `decisions is not None`), `"exam_attribution"` (if `attribution is not None`) (note: `normalize_envelope` sorts `checked_scope`).
  - `unchecked_scope` (exact order):
    1. `{"item": "drift_history", "reason": "not_provided"}` (if `history is None`)
    2. `{"item": "decision_ledger", "reason": "not_provided"}` (if `decisions is None`)
    3. `{"item": "exam_attribution", "reason": "not_provided"}` (if `attribution is None`)
- Exact finding templates & emission order (all with `confirmed_by="rule"`, `status="open"`, omitting `content` so `normalize_finding` hashes `summary`):
  1. **Status finding** (emitted first, ONLY when `recommendation["status"] in {"blocked", "halted"}`):
     - `logical_id`: `f"{clean_unit}:status:{status}"`
     - `summary`: `f"{clean_unit} is {status} at stage {stage} (target: {target_role})"`
     - `evidence`: `{"unit": clean_unit, "stage": stage, "status": status, "target_role": target_role, "next_action": next_action, "blocking_reasons": list(blocking_reasons)}`
  2. **Drift findings** (emitted next, one per triggered signal in `drift_report["signals"]`, preserving `DRIFT_SIGNALS` order):
     - `logical_id`: `f"{clean_unit}:drift:{sig['signal']}"`
     - `summary`: `f"{clean_unit} triggered drift signal '{sig['signal']}' ({sig['severity']})"`
     - `evidence`: `{"unit": clean_unit, "signal": sig["signal"], "actual": sig["actual"], "threshold": sig["threshold"], "severity": sig["severity"]}`

```python
{
    "unit": str,
    "stage": str,
    "status": str,
    "target_role": str,
    "next_action": str,
    "blocking_reasons": list[str],
    "drift": dict[str, Any] | None,
    "recommendation": dict[str, Any],
    "envelope": dict[str, Any],  # exact output of fact_envelope_core.normalize_envelope
}
```

### Error Handling Summary
- `TypeError`: non-`str` stage/outcome/severity/role/category, non-`dict` `gates`/`history`/`thresholds`/`drift_report`/`attribution`/complexity snapshot, non-`bool` gate/passed/`drift_detected`, non-`int` (including `bool`) counts/thresholds/`max_cc`, non-`list` `exam_outcomes`/`complexity_snapshots`/`triggered_signals`, or `TypeError` propagated from `guard_scope_core.evaluate_guard_strikes`.
- `ValueError`: invalid stage/outcome/severity/category/blame_role, unknown keys in `gates`/`history`/`thresholds`, missing required keys in `attribution`, non-monotonic gates, `manifest_sealed and halted`, negative counts/`max_cc`, `< 1` thresholds, empty/blank `unit` or `next_action` or `triggered_signal`, invalid `schema_version`, or `ValueError` propagated from `decision_ledger_core.evaluate_blocking_gate` / `guard_scope_core.evaluate_guard_strikes` / `fact_envelope_core.normalize_envelope`.
