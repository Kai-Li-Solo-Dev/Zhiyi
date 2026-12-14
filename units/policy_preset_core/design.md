# Unit Design: `policy_preset_core`

- **Unit**: `policy_preset_core` (Layer 1 — System Core, #6 in DAG)
- **Target Language**: Python 3.11+ (stdlib `typing.Any` + Layer-0 `zhiyi.core.fact_envelope_core`, zero I/O)
- **Direct Dependencies**:
  - `zhiyi.core.fact_envelope_core`: imports `require_non_empty_str`, `normalize_unchecked_scope`, `check_schema_compatibility`
  - `zhiyi.core.config_sandbox_core`: schema-compatible consumer of `evaluate_sandbox_policy` and `check_builder_cli_isolation` outputs
- **Complexity Ceiling**: Every function MUST satisfy `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25`
- **Role**: KP2a Architect Function List Lock ("法", updated for KP2b Cold Auditor fixes)

---

## 1. Module Constants (Immutable)

| Constant | Type | Exact Value |
| --- | --- | --- |
| `NON_OVERRIDABLE_INVARIANTS` | `tuple[str, ...]` | `("sandbox_fail_closed", "role_isolation", "sync_report_verify", "paper_not_pr_proof", "custom_gate_sandboxed")` |
| `INVARIANT_SET` | `frozenset[str]` | `frozenset(NON_OVERRIDABLE_INVARIANTS)` |
| `VALID_PRESETS` | `frozenset[str]` | `frozenset({"strict", "guided"})` |
| `VALID_GATE_MODES` | `frozenset[str]` | `frozenset({"block", "warn", "off"})` |
| `VALID_TOOL_STATUSES` | `frozenset[str]` | `frozenset({"ok", "missing", "timeout", "corrupt_json", "exec_error"})` |
| `VALID_CONFIG_SOURCES` | `frozenset[str]` | `frozenset({"repo", "user"})` |
| `VALID_ACCEPTANCE_TYPES` | `frozenset[str]` | `frozenset({"executable", "paper"})` |
| `VALID_STAGES` | `frozenset[str]` | `frozenset({"kp1", "kp4", "pr"})` |
| `VALID_FINDING_STATUSES` | `frozenset[str]` | `frozenset({"open", "confirmed", "rejected", "needs-info"})` |
| `VALID_CONFIRMED_BY` | `frozenset[str]` | `frozenset({"rule", "ai", "unchecked"})` |
| `_PRESET_DEFAULT_MODE` | `dict[str, str]` | `{"strict": "block", "guided": "warn"}` |
| `DEFAULT_PRESET_GATES` | `dict[str, dict[str, str]]` | `{"strict": {"tool_missing": "block", "schema_mismatch": "block", "rule_failure": "block", "acceptance_executable": "block", "manifest_hash": "block", "env_missing": "block", "product_review": "block", "unchecked_scope": "block"}, "guided": {"tool_missing": "warn", "schema_mismatch": "warn", "rule_failure": "warn", "acceptance_executable": "warn", "manifest_hash": "warn", "env_missing": "warn", "product_review": "warn", "unchecked_scope": "warn"}}` |
| `_TOOL_STATUS_META` | `dict[str, tuple[str, str, str]]` | `{"missing": ("tool_missing", "tool_missing", "tool {tool} is not installed"), "timeout": ("timeout", "unchecked_scope", "tool {tool} failed (timeout)"), "corrupt_json": ("corrupt_json", "unchecked_scope", "tool {tool} failed (corrupt_json)"), "exec_error": ("exec_error", "unchecked_scope", "tool {tool} failed (exec_error)")}` |

---

## 2. Locked Function List & Complexity Budget (20 Functions Total: 5 Public + 15 Private)

### 2.1 Public API (5 Functions)

| # | Signature | SPEC | Est. CC | Est. Nesting | Est. Lines |
| --- | --- | --- | --- | --- | --- |
| 1 | `resolve_policy(preset: str = "strict", gate_overrides: dict[Any, Any] \| None = None) -> dict[str, Any]` | SPEC-POL-01, 02 | 2 | 0 | 12 |
| 2 | `classify_tool_blind_spot(tool_name: str, status: str, reported_version: Any = None, min_supported: str = "1.0.0", max_major: int = 1, detail: str = "") -> dict[str, Any]` | SPEC-POL-03 | 5 | 2 | 20 |
| 3 | `check_custom_gate_execution(gate_name: str, config_source: str, sandboxed: bool, user_trusted: bool = False) -> dict[str, Any]` | SPEC-POL-01, 04 | 5 | 1 | 21 |
| 4 | `check_acceptance_proof(acceptance_type: str, stage: str, passed: bool) -> dict[str, Any]` | SPEC-POL-01, 05 | 5 | 1 | 19 |
| 5 | `evaluate_gate_verdict(merged_envelope: dict[Any, Any], policy: dict[Any, Any], sandbox_status: dict[Any, Any] \| None = None, runtime_checks: dict[Any, Any] \| None = None) -> dict[str, Any]` | SPEC-POL-01, 06, 07 | 4 | 1 | 22 |

### 2.2 Private Helper Functions (15 Functions)

| # | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
| --- | --- | --- | --- | --- | --- |
| 1 | `_require_bool(value: Any, field_name: str) -> bool` | Strictly check `type(value) is bool`; else raise `ValueError`. | 2 | 1 | 4 |
| 2 | `_require_dict(value: Any, field_name: str) -> dict[Any, Any]` | Check `isinstance(value, dict)`; else raise `ValueError`. | 2 | 1 | 4 |
| 3 | `_validate_choice(value: Any, allowed: frozenset[str], field_name: str) -> str` | Call `require_non_empty_str`, lowercase, validate membership in `allowed`; else raise `ValueError`. | 2 | 1 | 5 |
| 4 | `_apply_gate_overrides(gates: dict[str, str], gate_overrides: Any) -> list[str]` | Validate `gate_overrides`; reject invariant downgrades into sorted violations while keeping invariants locked; apply non-invariant overrides to `gates`. | 6 | 3 | 17 |
| 5 | `_validate_policy(policy: Any) -> tuple[str, dict[str, str], list[str]]` | Validate `policy` dict (`preset`, `gates`, `invariants`, `invariant_violations`), validate gate modes via `_validate_gate_map`, and detect tampered invariants. | 5 | 2 | 16 |
| 6 | `_validate_gate_map(raw_gates: Any) -> dict[str, str]` | Validate `policy["gates"]` is a `dict` of non-empty gate names to valid `VALID_GATE_MODES`; returns a clean copy. | 3 | 1 | 8 |
| 7 | `_collect_sandbox_violation(sandbox_status: Any, violations: list[str]) -> None` | If `sandbox_status` is not `None`, validate dict and record `sandbox_fail_closed` violation when `allowed is not True` or `fail_closed is True`. | 5 | 2 | 12 |
| 8 | `_record_gate_outcome(mode: str, message: str, blocking: list[str], warnings: list[str]) -> None` | Route `message` to `blocking` (`"block"`) or `warnings` (`"warn"`); ignore `"off"`. | 3 | 1 | 6 |
| 9 | `_collect_role_and_report_checks(checks: dict[Any, Any], violations: list[str]) -> None` | Read `checks.get("role_isolation_ok", True)` and `checks.get("report_verified", True)` (strict `_require_bool`) plus optional `builder_isolation`; append `role_isolation` / `sync_report_verify` violations. | 6 | 2 | 16 |
| 10 | `_collect_acceptance_check(checks: dict[Any, Any], gates: dict[str, str], preset: str, blocking: list[str], warnings: list[str], violations: list[str]) -> None` | Inspect optional `acceptance_check` in `runtime_checks`; route non-empty `invariant_violation` to `violations` or failed `allowed is False` via `gates.get(gate, _PRESET_DEFAULT_MODE[preset])`. | 5 | 2 | 16 |
| 11 | `_collect_custom_gate_checks(checks: dict[Any, Any], violations: list[str]) -> None` | Inspect optional `custom_gate_checks` list in `runtime_checks`; validate each item dict and append any non-empty `invariant_violation` to `violations`. | 5 | 2 | 13 |
| 12 | `_collect_tool_blind_spots(checks: dict[Any, Any], gates: dict[str, str], preset: str, blocking: list[str], warnings: list[str], tool_unchecked: list[dict[str, str]]) -> None` | Inspect `tool_blind_spots` list in `runtime_checks`; collect `unchecked_entry` and apply each blind spot's specific gate mode via `gates.get(gate, _PRESET_DEFAULT_MODE[preset])`. | 6 | 2 | 18 |
| 13 | `_classify_single_finding(finding: Any, gates: dict[str, str], preset: str, blocking: list[str], warnings: list[str], env_unchecked: list[dict[str, str]]) -> None` | Validate one finding dict; skip `"rejected"`, route `"rule"` via gate mode, `"ai"` to `warnings`, `"unchecked"` to `env_unchecked`. | 6 | 1 | 21 |
| 14 | `_apply_unchecked_gate(unchecked: list[dict[str, str]], gates: dict[str, str], preset: str, blocking: list[str], warnings: list[str]) -> None` | Apply `gates.get("unchecked_scope", _PRESET_DEFAULT_MODE[preset])` to each normalized envelope-level unchecked item. | 3 | 1 | 9 |
| 15 | `_build_verdict(preset: str, blocking: list[str], warnings: list[str], unchecked: list[dict[str, str]], violations: list[str]) -> dict[str, Any]` | Deduplicate/sort lists, normalize `unchecked_disclosures`, compute `(status, exit_code, allow_llm_audit)`, return final verdict dict. | 5 | 1 | 20 |

> **Complexity Audit Note**: All 20 functions (5 public + 15 private) stay strictly within `CC <= 6`, `nesting <= 3`, and `non-empty lines <= 25`.
---

## 3. Detailed Function Contracts

### 3.1 `resolve_policy(preset="strict", gate_overrides=None)`
- **Validation**:
  - `preset`: `_validate_choice(preset, VALID_PRESETS, "preset")`.
  - `gate_overrides`: `None` or `dict`. Each key: `require_non_empty_str(k, "gate_name").lower()`. Each value: `_validate_choice(v, VALID_GATE_MODES, f"gate mode for {key}")`.
- **Invariant Lock**:
  - `invariants = {inv: "block" for inv in NON_OVERRIDABLE_INVARIANTS}`.
  - If `key in INVARIANT_SET`:
    - If `mode != "block"`: record `f"{key}: cannot set non-overridable invariant to '{mode}'"` in `invariant_violations`. Never write to `gates`.
    - If `mode == "block"`: valid no-op (not added to `gates`).
  - If `key not in INVARIANT_SET`: `gates[key] = mode`.
- **Return Schema**:
  ```python
  {
      "preset": "strict",               # "strict" | "guided"
      "invariants": {
          "sandbox_fail_closed": "block",
          "role_isolation": "block",
          "sync_report_verify": "block",
          "paper_not_pr_proof": "block",
          "custom_gate_sandboxed": "block",
      },
      "gates": { ... },                 # resolved dict[str, str]
      "invariant_violations": [...],    # sorted deduplicated list[str]
      "valid": True,                    # len(invariant_violations) == 0
  }
  ```

### 3.2 `classify_tool_blind_spot(tool_name, status, reported_version=None, min_supported="1.0.0", max_major=1, detail="")`
- **Validation**:
  - `tool = require_non_empty_str(tool_name, "tool_name")`.
  - `st = _validate_choice(status, VALID_TOOL_STATUSES, "status")`.
  - `type(detail) is str` (else `ValueError`).
- **Behavior**:
  - `st == "ok"`: calls `fact_envelope_core.check_schema_compatibility(reported_version, min_supported, max_major)`.
    - Compatible -> `{"tool": tool, "category": "checked", "gate": "", "unchecked_entry": None}`.
    - Not compatible -> `{"tool": tool, "category": "schema_mismatch", "gate": "schema_mismatch", "unchecked_entry": {"item": f"tool:{tool}", "reason": compat["reason"]}}`.
  - `st != "ok"`: looks up `(category, gate, tmpl) = _TOOL_STATUS_META[st]`; `reason = detail.strip() or tmpl.format(tool=tool)`; returns `{"tool": tool, "category": category, "gate": gate, "unchecked_entry": {"item": f"tool:{tool}", "reason": reason}}`.

### 3.3 `check_custom_gate_execution(gate_name, config_source, sandboxed, user_trusted=False)`
- **Validation**:
  - `gate = require_non_empty_str(gate_name, "gate_name")`.
  - `src = _validate_choice(config_source, VALID_CONFIG_SOURCES, "config_source")`.
  - `_require_bool(sandboxed, "sandboxed")`, `_require_bool(user_trusted, "user_trusted")`.
- **Behavior**:
  - `sandboxed is True` -> `{"gate": gate, "allowed": True, "execution_mode": "sandboxed", "invariant_violation": ""}`.
  - `src == "user"` and `user_trusted is True` -> `{"gate": gate, "allowed": True, "execution_mode": "user_trusted_host", "invariant_violation": ""}`.
  - `src == "repo"` -> `{"gate": gate, "allowed": False, "execution_mode": "rejected", "invariant_violation": f"custom_gate_sandboxed: repo custom gate '{gate}' cannot run unsandboxed on host"}`.
  - `src == "user"` and `user_trusted is False` -> `{"gate": gate, "allowed": False, "execution_mode": "rejected", "invariant_violation": f"custom_gate_sandboxed: user custom gate '{gate}' requires sandbox or explicit user trust"}`.

### 3.4 `check_acceptance_proof(acceptance_type, stage, passed)`
- **Validation**:
  - `acc_type = _validate_choice(acceptance_type, VALID_ACCEPTANCE_TYPES, "acceptance_type")`.
  - `stg = _validate_choice(stage, VALID_STAGES, "stage")`.
  - `_require_bool(passed, "passed")`.
- **Behavior**:
  - `acc_type == "paper"` and `stg in {"kp4", "pr"}`:
    `{"acceptance_type": "paper", "stage": stg, "allowed": False, "invariant_violation": f"paper_not_pr_proof: paper acceptance cannot serve as final proof for stage '{stg}'", "gate": "acceptance_executable"}`.
  - `passed is False`:
    `gate = "acceptance_executable" if acc_type == "executable" else "paper_walkthrough"`
    `{"acceptance_type": acc_type, "stage": stg, "allowed": False, "invariant_violation": "", "gate": gate}`.
  - `passed is True`:
    `{"acceptance_type": acc_type, "stage": stg, "allowed": True, "invariant_violation": "", "gate": ""}`.

### 3.5 `evaluate_gate_verdict(merged_envelope, policy, sandbox_status=None, runtime_checks=None)`
- **Default Gate Mode**:
  - `default_mode = _PRESET_DEFAULT_MODE[preset]` (`"block"` for `"strict"`, `"warn"` for `"guided"`). Every gate lookup (`gates.get(gate_key, default_mode)`) uses this fallback so custom gates and `"paper_walkthrough"` never raise `KeyError`.
- **Validation**:
  - `merged_envelope`: dict with `findings` (`list`) and `unchecked_scope` (validated via `normalize_unchecked_scope`).
  - `policy`: validated via `_validate_policy` (validates `preset`, `gates`, `invariants`, `invariant_violations`; if any of the 5 invariants in `policy["invariants"]` is missing or `!= "block"`, appends `f"{inv}: invariant must remain locked to 'block'"`).
  - `sandbox_status`: `None` or `dict`. If `allowed is not True` or `fail_closed is True`: appends `f"sandbox_fail_closed: {reason}"` (`reason` defaults to `"sandbox policy denied execution"` if absent/empty).
  - `runtime_checks`: `None` or `dict`. All present optional fields are strictly validated:
    - `role_isolation_ok`: read via `checks.get("role_isolation_ok", True)` (validated with `_require_bool`). If `False` -> `"role_isolation: role whitelist isolation check failed"`.
    - `builder_isolation`: `dict`. If `allowed is not True` or `fail_closed is True` -> `"role_isolation: code builder CLI physical isolation failed"`.
    - `report_verified`: read via `checks.get("report_verified", True)` (validated with `_require_bool`). If `False` -> `"sync_report_verify: auditor report failed synchronous verification"`.
    - `acceptance_check`: `dict`. If non-empty `invariant_violation` -> append to `violations`; else if `allowed is False` -> `_record_gate_outcome` with `gates.get(gate, default_mode)` and message `f"acceptance:{acc_type}:{stage}: acceptance check failed"`.
    - `custom_gate_checks`: `list` of `dict`. Each non-empty `invariant_violation` -> append to `violations`.
    - `tool_blind_spots`: `list` of `dict`. For each item with non-`None` `unchecked_entry` (`dict` with `item`, `reason`): append `unchecked_entry` to `tool_unchecked` and apply `gates.get(spot["gate"], default_mode)` with message `f"{spot['category']}:{entry['item']}: {entry['reason']}"`.
- **Finding Evaluation**:
  - Each finding in `merged_envelope["findings"]` must be a `dict` with non-empty `logical_id`, `summary`, `confirmed_by` in `VALID_CONFIRMED_BY`, and `status` in `VALID_FINDING_STATUSES` (default `"open"`).
  - `status == "rejected"` -> skipped.
  - `confirmed_by == "rule"` -> gate key is `finding["gate"]` (validated non-empty str, lowercased) if present, else `"rule_failure"`; `mode = gates.get(gate_key, gates.get("rule_failure", default_mode))`; `_record_gate_outcome(mode, f"{logical_id}: {summary}", blocking, warnings)`.
  - `confirmed_by == "ai"` -> `warnings.append(f"[ai] {logical_id}: {summary}")`.
  - `confirmed_by == "unchecked"` -> `env_unchecked.append({"item": logical_id, "reason": summary})`.
- **Unchecked Scope & Honest Disclosure**:
  - `env_unchecked` is normalized via `normalize_unchecked_scope` and evaluated against `gates.get("unchecked_scope", default_mode)` with message `f"unchecked:{item}: {reason}"`.
  - Final `unchecked_disclosures = normalize_unchecked_scope(env_unchecked + tool_unchecked)`.
- **Verdict Precedence & Return Schema**:
  - `invariant_violations` non-empty -> `status="block"`, `exit_code=3`, `allow_llm_audit=False`.
  - `blocking_reasons` non-empty -> `status="block"`, `exit_code=1`, `allow_llm_audit=False`.
  - `warnings` or `unchecked_disclosures` non-empty -> `status="warn"`, `exit_code=0`, `allow_llm_audit=True`.
  - Otherwise -> `status="pass"`, `exit_code=0`, `allow_llm_audit=True`.
  ```python
  {
      "status": "pass",                 # "pass" | "warn" | "block"
      "exit_code": 0,                   # 0 | 1 | 3
      "allow_llm_audit": True,          # bool
      "preset": "strict",               # "strict" | "guided"
      "blocking_reasons": [],           # sorted deduplicated list[str]
      "warnings": [],                   # sorted deduplicated list[str]
      "unchecked_disclosures": [],      # normalized list[dict[str, str]]
      "invariant_violations": [],       # sorted deduplicated list[str]
  }
  ```

---

## 4. Python Defensive Checklist
1. **Strict Booleans**: All boolean flags (`sandboxed`, `user_trusted`, `passed`, `role_isolation_ok`, `report_verified`) use `type(v) is bool`; `allowed`/`fail_closed` checks use `is not True` / `is True`.
2. **Unhashable Safety**: Always validate `isinstance(v, str)` (via `require_non_empty_str`) before any `in VALID_*` or `in INVARIANT_SET` lookup so unhashable inputs (`[]`, `{}`) raise `ValueError`, never `TypeError`.
3. **Case-Insensitive Invariant Guard**: Gate override keys are stripped and lowercased before checking `INVARIANT_SET`, preventing `"Sandbox_Fail_Closed": "off"` bypasses.
4. **Purity**: Never mutate caller-provided dicts or lists (`merged_envelope`, `policy`, `gate_overrides`, `sandbox_status`, `runtime_checks`).
