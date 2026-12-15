# Unit Spec: `role_access_core`

- **Unit**: `role_access_core` (Layer 1 — System Core, `#7` in DAG)
- **Language**: Python 3.11+ (stdlib only, zero file/network/subprocess I/O)
- **Direct Dependencies**:
  - `zhiyi/core/fact_envelope_core.py` (aligned with `FactEnvelope` schema & `require_non_empty_str`)
  - `zhiyi/core/decision_ledger_core.py` (aligned with reconciled decision schema & `effective_status` sets)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal

Enforce the fail-closed Five-Role Visibility Whitelist, deterministic slicing of tool outputs (`catalog`, `FactEnvelope`) and reconciled `decision_ledger` entries per role/mode/unit, and the Code Builder physical zero-access dispatch boundary. All Layer-2 runners (`pipeline.py`, `model_client.py`) and Layer-1 prompt assembly (`kp_prep_design_core`) rely on this unit as the single non-overridable source of truth for role isolation.

## Numbered Requirements

- **SPEC-ROLE-01 (Canonical Roles & Mode Distinction — Fail-Closed)**:
  - Exactly 5 canonical roles are recognized: `maintainer`, `overall_auditor`, `architect`, `co_auditor`, `code_builder`.
  - `overall_auditor` MUST specify an explicit `mode` of either `"gate_map"` or `"gate_diff"` (`None` or any other value MUST raise `ValueError`).
  - The other 4 roles accept `mode=None` or `mode="default"` (normalized to `"default"`); any other `mode` MUST raise `ValueError`.
  - Unknown, whitespace-padded, empty, or non-string `role` or `mode` MUST raise `ValueError` (never leaking `TypeError` for unhashable inputs).

- **SPEC-ROLE-02 (Five-Role Visibility Whitelist & Execution Isolation Flags)**:
  - Each `(role, mode)` resolves to a fresh deep-copied policy dict containing:
    - `role`, `mode`, `allowed_artifacts` (sorted `list[str]`), `forbidden_artifacts` (sorted complement of `KNOWN_ARTIFACTS`),
    - `conversation_history` (`bool`), `read_only` (`bool`), `tools_disabled` (`bool`), `empty_temp_dir` (`bool`), `single_turn_no_retry` (`bool`),
    - `decision_visibility` (`"all" | "signed_non_stale_unit" | "signed_non_stale" | "none"`),
    - `catalog_scope` (`"full" | "unit_slice" | "diff_only" | "none"`).
  - Exact role invariants:
    - `maintainer` (`default`): allowed `["acceptance", "catalog", "conversation_history", "decisions", "spec", "structure_map", "zhiyienv", "zhiyilink"]`; `conversation_history=True`, `read_only=False`, `decision_visibility="all"`, `catalog_scope="full"`.
    - `overall_auditor` (`gate_map`): allowed `["acceptance", "decisions", "spec", "structure_map"]`; `conversation_history=False`, `read_only=True`, `decision_visibility="all"`, `catalog_scope="none"`.
    - `overall_auditor` (`gate_diff`): allowed `["decisions", "diff_slice", "guard_scope", "spec", "structure_map", "zhiyienv", "zhiyilink", "zhiyimap_diff"]`; `conversation_history=False`, `read_only=True`, `decision_visibility="all"`, `catalog_scope="diff_only"`.
    - `architect` (`default`): allowed `["catalog_unit_slice", "conversation_history", "decisions", "spec"]`; `conversation_history=True`, `read_only=False`, `decision_visibility="signed_non_stale_unit"`, `catalog_scope="unit_slice"`.
    - `co_auditor` (`default`): allowed `["cases", "catalog_unit_slice", "decisions", "design", "spec"]`; `conversation_history=False`, `read_only=True`, `decision_visibility="signed_non_stale"`, `catalog_scope="unit_slice"`.
    - `code_builder` (`default`): allowed ONLY `["prompt_fn", "upstream_signatures"]`; `conversation_history=False`, `read_only=True`, `tools_disabled=True`, `empty_temp_dir=True`, `single_turn_no_retry=True`, `decision_visibility="none"`, `catalog_scope="none"`.

- **SPEC-ROLE-03 (Fail-Closed Artifact Class Check)**:
  - `is_artifact_allowed(role, artifact_class, mode=None)` validates `(role, mode)` and requires `artifact_class` to be a non-empty string with no leading/trailing whitespace (otherwise raises `ValueError`).
  - Returns `True` ONLY when `artifact_class` is in the role's `allowed_artifacts`; returns `False` for both explicitly forbidden and unknown artifact classes.

- **SPEC-ROLE-04 (Catalog Slicing per Role & Unit)**:
  - `slice_catalog_for_role(role, catalog, unit_id=None, mode=None)` validates `(role, mode)` and requires `catalog` to be a `dict` (else raises `ValueError`).
  - `catalog_scope == "full"` (`maintainer`): returns a fresh deep copy of `catalog`.
  - `catalog_scope == "unit_slice"` (`architect`, `co_auditor`): REQUIRES non-empty `unit_id` (else raises `ValueError`), requires `catalog.get("units")` to be a `dict` (else raises `ValueError`), and returns ONLY `{"unit_id": clean_unit_id, "interfaces": [...], "importers": [...], "env_vars": [...], "spec": <value_or_None>}` for that unit (deep-copied, stripping all other units and repo-wide fields; missing unit yields empty lists and `spec=None`).
  - `catalog_scope in {"none", "diff_only"}` (`code_builder`, `overall_auditor`): returns `{}`.

- **SPEC-ROLE-05 (FactEnvelope Slicing per Role, Unit, and Changed Files)**:
  - `slice_envelope_for_role(role, envelope, unit_id=None, changed_files=None, mode=None)` validates `(role, mode)`, validates `envelope` structure aligned with `fact_envelope_core` (`dict` with non-empty `source`, list `checked_scope`, list `unchecked_scope`, list of dict `findings`), and validates optional `unit_id` / `changed_files`.
  - Maps `source` via canonical map (`zhiyimap -> catalog`, `zhiyimap_diff -> zhiyimap_diff`, `zhiyilink -> zhiyilink`, `zhiyienv -> zhiyienv`, `guard_scope -> guard_scope`). Unknown sources or sources not permitted for `(role, mode)` return `{}` (fail-closed).
  - When permitted, preserves `source`, optional `schema_version`, `checked_scope`, and `unchecked_scope` (never suppressing blind spots), and filters `findings` by `unit_id` (`evidence["unit_id"]`) and/or normalized `changed_files` (`evidence["file"]` or `evidence["path"]`) using AND semantics when both are provided. Findings with non-dict `evidence` or missing/invalid evidence paths return `False` (excluded, not raised) when a filter is active.

- **SPEC-ROLE-06 (Reconciled Decision Ledger Slicing per Role & Unit)**:
  - `slice_decisions_for_role(role, reconciled_entries, unit_id=None, mode=None)` validates `(role, mode)` and validates `reconciled_entries` as a `list` of `dict`s aligned with `decision_ledger_core` (non-empty trimmed `id`, non-empty trimmed `scope`, and `effective_status` in `{"open", "confirmed", "rejected", "waived", "stale", "archived"}`).
  - Filtering by `decision_visibility`:
    - `"none"` (`code_builder`): always returns `[]`.
    - `"signed_non_stale_unit"` (`architect`): REQUIRES non-empty `unit_id` (else raises `ValueError`); returns only entries with `effective_status in {"confirmed", "rejected", "waived"}` whose trimmed `scope` matches `{unit_id, f"unit:{unit_id}", "global"}`. Strictly excludes `"open"`, `"stale"`, `"archived"`, and other units.
    - `"signed_non_stale"` (`co_auditor`): returns only entries with `effective_status in {"confirmed", "rejected", "waived"}` (and if `unit_id` is provided, also filters by unit/global scope).
    - `"all"` (`maintainer`, `overall_auditor`): returns all non-`"archived"` entries (and if `unit_id` is provided, also filters by unit/global scope).
  - Preserves input order and returns fresh deep copies without mutating caller inputs.

- **SPEC-ROLE-07 (Pre-Dispatch Boundary & Builder Zero-Access Validation)**:
  - `validate_dispatch_boundary(role, artifact_map, file_paths=None, mode=None)` validates `artifact_map` is a `dict` with exact non-empty string keys and `file_paths` is `None` or a `list` of exact non-empty strings without leading/trailing whitespace or newlines (raising `ValueError` on structural type/whitespace/empty-path errors, including `"./"` or `"prompt_foo.txt\n"`).
  - On unknown/invalid `role` or `mode`: fails closed by returning `{"allowed": False, "violations": ["invalid_role_or_mode"], "sanitized_keys": []}`.
  - Checks every key in `artifact_map` (sorted): permitted keys go to `sanitized_keys`; known-but-forbidden keys record `"forbidden_artifact:<key>"`; unknown keys record `"unknown_artifact:<key>"`.
  - Checks every path in `file_paths` (after normalizing `\` -> `/`, collapsing `//`, stripping leading `./` prefixes):
    - Any path ending with `/` (empty basename) or containing `..` or `.zhiyi` segment (case-insensitive) is ALWAYS rejected as `"forbidden_path:<norm_path>"`.
    - `prompt_fn` (`prompt_<ident>.txt`) is matched case-sensitively; all other sensitive artifact filename patterns (`cases_*.json`, `catalog.json`, `decisions.json`, etc.) are matched case-insensitively on `basename.lower()`.
    - For `code_builder`: ONLY top-level relative `prompt_<ident>.txt` paths are permitted; ANY other path (including case variants like `Cases_foo.JSON`, `catalog.json`, `decisions.json`, `.zhiyi/*`, subdirectories, absolute paths, or arbitrary source files) is rejected as `"forbidden_path:<norm_path>"`.
    - For other roles: any path whose basename matches a known artifact pattern disallowed for `(role, mode)` is rejected as `"forbidden_path:<norm_path>"`.
  - Returns `{"allowed": bool, "violations": list[str], "sanitized_keys": list[str]}` where `allowed` is `len(violations) == 0`.

- **SPEC-ROLE-08 (Determinism, Immutability, & Zero I/O)**:
  - Pure Python stdlib only; zero filesystem, environment, network, or subprocess access.
  - No function may mutate caller-supplied dicts or lists.

## Boundaries & Non-Goals

- Does NOT read `catalog.json`, `decisions.json`, or `spec.md` from disk.
- Does NOT invoke LLMs, spawn sandboxes, or format `prompt_<fn>.txt` prose (prompt assembly belongs to `#12 kp_prep_design_core`).
