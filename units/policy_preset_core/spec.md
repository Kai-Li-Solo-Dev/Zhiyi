# Unit Spec: `policy_preset_core`

- **Unit**: `policy_preset_core` (Layer 1 — System Core, #6 in DAG)
- **Language**: Python 3.11+ (stdlib only, zero file/network/subprocess I/O)
- **Direct Dependencies**:
  - `zhiyi.core.fact_envelope_core` (`require_non_empty_str`, `normalize_unchecked_scope`, `check_schema_compatibility`)
  - `zhiyi.core.config_sandbox_core` (consumes `evaluate_sandbox_policy` and `check_builder_cli_isolation` output schemas)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Enforce Zhiyi vNext's 5 non-overridable security & collaboration invariants, resolve user-adjustable presets (`strict` / `guided`) and `[gates]` overrides (`block` / `warn` / `off`), classify external tool blind spots into honest `unchecked` entries, and compute deterministic gate verdicts (`pass` / `warn` / `block`, exit codes `0` / `1` / `3`, and `allow_llm_audit`).

## Numbered Requirements

- **SPEC-POL-01 (5 Non-Overridable Invariants)**:
  The system permanently defines 5 invariants in canonical order:
  1. `sandbox_fail_closed` — Tier-1 sandbox probe failure or Tier-2 platform denial always fails closed; never downgrades to bare host execution.
  2. `role_isolation` — `role_access_core` 5-role whitelist and Code Builder physical zero-access isolation cannot be disabled.
  3. `sync_report_verify` — `report_verify_core` must synchronously verify all Auditor reports before acceptance.
  4. `paper_not_pr_proof` — `acceptance.json` entries of type `paper` can never serve as final proof for `kp4` or `pr`.
  5. `custom_gate_sandboxed` — custom commands mounted in repo-level `zhiyi.toml [gates]` cannot run unsandboxed on the host.
  None of these 5 invariants may ever be set to `warn` or `off`.

- **SPEC-POL-02 (Built-in Presets & `[gates]` Override Resolution)**:
  `resolve_policy(preset="strict", gate_overrides=None)` resolves a normalized policy:
  - `preset` must be `"strict"` or `"guided"` (trimmed, case-insensitive; invalid/non-string raises `ValueError`).
  - Default built-in gates (`tool_missing`, `schema_mismatch`, `rule_failure`, `acceptance_executable`, `manifest_hash`, `env_missing`, `product_review`, `unchecked_scope`) are all `"block"` under `strict` and all `"warn"` under `guided`.
  - `gate_overrides`, if not `None`, must be a `dict` mapping non-empty gate names (trimmed, lowercased) to `"block"`, `"warn"`, or `"off"` (trimmed, case-insensitive). Any non-dict, empty/non-string key, or unsupported mode raises `ValueError`.
  - Valid non-invariant overrides update `gates` (supporting both built-in and custom gate names).
  - Attempting to override any of the 5 invariants (case-insensitively) to `"warn"` or `"off"` MUST NOT downgrade `invariants`; it locks all 5 invariants to `"block"`, appends a deterministic violation string to sorted `invariant_violations`, and sets `valid = False`. Setting an invariant explicitly to `"block"` is a valid no-op.

- **SPEC-POL-03 (Honest External Tool Blind-Spot Classification)**:
  `classify_tool_blind_spot(tool_name, status, reported_version=None, min_supported="1.0.0", max_major=1, detail="")`:
  - `tool_name` must be a non-empty string; `status` must be in `{"ok", "missing", "timeout", "corrupt_json", "exec_error"}` (trimmed, case-insensitive); `detail` must be a `str` (else `ValueError`).
  - When `status == "ok"`, delegates version validation to `fact_envelope_core.check_schema_compatibility(reported_version, min_supported, max_major)`:
    - Compatible -> `category="checked"`, `gate=""`, `unchecked_entry=None`.
    - Incompatible or invalid version -> `category="schema_mismatch"`, `gate="schema_mismatch"`, `unchecked_entry={"item": "tool:<tool_name>", "reason": compat["reason"]}`.
  - When `status == "missing"` -> `category="tool_missing"`, `gate="tool_missing"`, `unchecked_entry={"item": "tool:<tool_name>", "reason": detail.strip() or "tool <tool_name> is not installed"}`.
  - When `status` is `"timeout"`, `"corrupt_json"`, or `"exec_error"` -> `category=status`, `gate="unchecked_scope"`, `unchecked_entry={"item": "tool:<tool_name>", "reason": detail.strip() or "tool <tool_name> failed (<status>)"}`.

- **SPEC-POL-04 (Custom Gate Execution Safety — `custom_gate_sandboxed`)**:
  `check_custom_gate_execution(gate_name, config_source, sandboxed, user_trusted=False)`:
  - `gate_name` must be a non-empty string; `config_source` in `{"repo", "user"}` (trimmed, case-insensitive); `sandboxed` and `user_trusted` must be strict `bool` (else `ValueError`).
  - `sandboxed is True` -> `allowed=True`, `execution_mode="sandboxed"`, `invariant_violation=""`.
  - `sandboxed is False` and `config_source == "user"` and `user_trusted is True` -> `allowed=True`, `execution_mode="user_trusted_host"`, `invariant_violation=""`.
  - `sandboxed is False` and `config_source == "repo"` (even if `user_trusted=True`) -> `allowed=False`, `execution_mode="rejected"`, non-empty `invariant_violation` prefixed with `"custom_gate_sandboxed:"`.
  - `sandboxed is False` and `config_source == "user"` and `user_trusted is False` -> `allowed=False`, `execution_mode="rejected"`, non-empty `invariant_violation` prefixed with `"custom_gate_sandboxed:"`.

- **SPEC-POL-05 (Acceptance Proof Enforcement — `paper_not_pr_proof`)**:
  `check_acceptance_proof(acceptance_type, stage, passed)`:
  - `acceptance_type` in `{"executable", "paper"}` (trimmed, case-insensitive); `stage` in `{"kp1", "kp4", "pr"}` (trimmed, case-insensitive); `passed` strict `bool` (else `ValueError`).
  - `acceptance_type == "paper"` at stage `"kp4"` or `"pr"` -> `allowed=False`, `gate="acceptance_executable"`, non-empty `invariant_violation` prefixed with `"paper_not_pr_proof:"` (regardless of `passed`).
  - Otherwise, if `passed is False` -> `allowed=False`, `invariant_violation=""`, `gate="acceptance_executable"` (for `"executable"`) or `"paper_walkthrough"` (for `"paper"` at `"kp1"`).
  - Otherwise -> `allowed=True`, `invariant_violation=""`, `gate=""`.

- **SPEC-POL-06 (Deterministic Gate Verdict & Honest Disclosure)**:
  `evaluate_gate_verdict(merged_envelope, policy, sandbox_status=None, runtime_checks=None)`:
  - Consumes a merged `FactEnvelope` (`fact_envelope_core.merge_envelopes` schema), a resolved `policy`, optional `sandbox_status` (`config_sandbox_core.evaluate_sandbox_policy` schema), and optional `runtime_checks`.
  - Any policy invariant tampering or existing `policy["invariant_violations"]`, denied/fail-closed `sandbox_status`, failed `role_isolation_ok` or `builder_isolation`, failed `report_verified`, `paper_not_pr_proof` violation, or `custom_gate_sandboxed` violation populates `invariant_violations`.
  - Active findings (`status != "rejected"`):
    - `confirmed_by == "rule"` applies `policy["gates"]` for `finding["gate"]` (if present) or `"rule_failure"` (`block` -> `blocking_reasons`, `warn` -> `warnings`, `off` -> ignored).
    - `confirmed_by == "ai"` appends `"[ai] <logical_id>: <summary>"` to `warnings`.
    - `confirmed_by == "unchecked"` appends `{"item": logical_id, "reason": summary}` to envelope unchecked items.
  - Envelope unchecked items apply `policy["gates"]["unchecked_scope"]`; `runtime_checks["tool_blind_spots"]` apply each blind spot's own `gate` (`tool_missing`, `schema_mismatch`, or `unchecked_scope`).
  - All unchecked items (from envelope, `unchecked` findings, and `tool_blind_spots`) are normalized and deduplicated via `fact_envelope_core.normalize_unchecked_scope` into `unchecked_disclosures`.
  - Verdict priority:
    1. `invariant_violations` non-empty -> `status="block"`, `exit_code=3`, `allow_llm_audit=False`.
    2. `blocking_reasons` non-empty -> `status="block"`, `exit_code=1`, `allow_llm_audit=False`.
    3. `warnings` or `unchecked_disclosures` non-empty -> `status="warn"`, `exit_code=0`, `allow_llm_audit=True` (never disguised as `"pass"` when blind spots exist).
    4. Otherwise -> `status="pass"`, `exit_code=0`, `allow_llm_audit=True`.

- **SPEC-POL-07 (Strict Input Validation & Purity)**:
  - All invalid types, unhashable values, non-bool flags (`1`/`0`/`"true"`), empty strings, or invalid enum choices MUST raise `ValueError` (never leaking `TypeError`).
  - All functions are pure and MUST NOT mutate caller-supplied `dict` or `list` inputs.

## Boundaries & Non-Goals
- Pure Python 3.11+ stdlib + Layer-0 core imports only (`typing.Any`, `zhiyi.core.fact_envelope_core`).
- Zero filesystem, TOML parsing, environment reading, subprocess, or network I/O.
