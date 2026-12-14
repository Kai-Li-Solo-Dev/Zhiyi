# Unit Design: `link_review_core`

- **Unit**: `link_review_core` (Layer 1 — System Core, #11 in DAG)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib + Layer-0 Core, zero I/O)**: `re`, `typing.Any`, `zhiyi.core.fact_envelope_core.normalize_envelope`, `zhiyi.core.fact_envelope_core.require_non_empty_str`
- **Complexity Budget (strict)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## 1. Module Constants

| Constant | Value / Definition | Purpose |
| --- | --- | --- |
| `ENVELOPE_SOURCE` | `"link_review_core"` | `FactEnvelope` `source` identifier (SPEC-LNK-06) |
| `MANIFEST_HASH_FIELDS` | `("shipped_sha256", "spec_sha256", "design_sha256", "cases_sha256")` | Ordered SHA-256 fields checked in `.build_manifest.json` (SPEC-LNK-04) |
| `MANIFEST_STATUSES` | `frozenset({"clean", "hash_drift", "path_drift", "duplicate_source", "missing_manifest"})` | Exact allowed manifest reconciliation states (SPEC-LNK-04) |
| `SUPPORTED_FINDING_KINDS` | `frozenset({"missing_manifest", "hash_drift", "path_drift", "duplicate_source", "spec_without_code", "code_without_spec", "broken_fqn_link", "missing_doc_map_entry"})` | Allowed deterministic `product-review` finding kinds (SPEC-LNK-05) |
| `_UNIT_NAME_RE` | `re.compile(r"\A[a-z][a-z0-9_]*\Z", re.ASCII)` | Valid snake_case unit identifier (SPEC-LNK-01, 02) |
| `_UNIT_FQN_RE` | `re.compile(r"\Aunit:([a-z][a-z0-9_]*)::([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\Z", re.ASCII)` | Single-pass anchored regex for unit-scoped FQN (`CC <= 3` in `parse_logical_fqn`) (SPEC-LNK-01) |
| `_MODULE_FQN_RE` | `re.compile(r"\A([A-Za-z_][A-Za-z0-9_]*(?:[./][A-Za-z_][A-Za-z0-9_]*)*)::([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\Z", re.ASCII)` | Single-pass anchored regex for module-scoped FQN (`CC <= 3` in `parse_logical_fqn`) (SPEC-LNK-01) |
| `_REL_ROOT_RE` | `re.compile(r"\A[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\Z", re.ASCII)` | Single-pass anchored regex for relative POSIX `target_src_root` after trailing `/` strip (SPEC-LNK-02) |
| `_EXT_RE` | `re.compile(r"\A\.[A-Za-z0-9]+\Z", re.ASCII)` | Valid file extension (e.g. `".py"`, `".rs"`) (SPEC-LNK-02) |
| `_SHA256_RE` | `re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)` | Valid 64-char lowercase hex SHA-256 digest (SPEC-LNK-04) |
| `_DIAGNOSTIC_TEMPLATES` | `dict[str, tuple[str \| None, str, str, str, str]]` | Maps each `kind` to `(subject_key, default_subject, why_tpl, how_tpl, next_cmd)` (SPEC-LNK-05) |

## 2. Return & Data Schemas

- **`parse_logical_fqn` return dict**:
  ```python
  {"kind": "unit" | "module", "target": str, "symbol": str, "canonical": str}
  ```
- **`audit_unit_links` return dict**:
  ```python
  {
      "unit": str,
      "expected_shipped_path": str,
      "duplicate_sources": list[str],
      "spec_without_code": list[str],
      "code_without_spec": list[str],
      "broken_fqn_links": list[dict[str, str]],  # {"spec_id", "fqn", "reason"}
      "valid_links": list[dict[str, str]],       # {"spec_id", "fqn", "symbol", "path"}
      "ok": bool,
  }
  ```
- **`reconcile_manifest` return dict**:
  ```python
  {
      "unit": str,
      "status": "clean" | "hash_drift" | "path_drift" | "duplicate_source" | "missing_manifest",
      "expected_shipped_path": str,
      "recorded_shipped_path": str | None,
      "path_mismatch": bool,
      "drifted_hashes": list[dict[str, str]],    # {"field", "recorded", "actual"}
      "has_duplicate_source": bool,
      "ok": bool,
  }
  ```
- **`build_review_diagnostic` return dict**:
  ```python
  {
      "kind": str,
      "unit": str,
      "logical_id": str,   # f"link_review:{unit}:{kind}:{subject}"
      "where": str,        # f"{path} ({unit})"
      "why": str,
      "how": str,
      "next": str,
      "patch": {"op": "add" | "replace" | "remove", "path": str, "value": Any},
  }
  ```
- **`build_link_review_envelope` return dict**: Exact `FactEnvelope` returned by `fact_envelope_core.normalize_envelope("link_review_core", schema_version, checked_scope, unchecked_scope, findings)`.

## 3. Exact Function List Lock ("法") — Public API (6 Functions)

| Function | Exact Signature | Spec | Est. CC / Nesting / Lines | Contract Summary |
| --- | --- | --- | --- | --- |
| `parse_logical_fqn` | `(fqn: Any) -> dict[str, str]` | SPEC-LNK-01 | `3 / 1 / 12` | Validates non-empty string via `require_non_empty_str`, then matches anchored `_UNIT_FQN_RE` or `_MODULE_FQN_RE` (normalizing `/` to `.` in module targets). Rejects internal whitespace, missing/multiple `::`, uppercase units, and invalid identifiers with `ValueError`. |
| `resolve_unit_source_path` | `(unit_name: Any, target_src_root: Any, ext: str = ".py") -> str` | SPEC-LNK-02 | `2 / 1 / 7` | Validates `unit_name` via `_validate_unit_name`, `target_src_root` via `_normalize_rel_root`, and `ext` via `_EXT_RE`. Returns `f"{clean_root}/{clean_unit}{clean_ext}"`. |
| `audit_unit_links` | `(unit_name: Any, target_src_root: Any, spec_ids: Any, code_symbols: Any, fqn_links: Any, unit_dir_files: Any, ext: str = ".py") -> dict[str, Any]` | SPEC-LNK-03 | `2 / 0 / 18` | Validates inputs, resolves `expected_shipped_path` and `expected_module` (`f"{clean_root.replace('/', '.')}.{clean_unit}"`), detects duplicate sources via `_find_duplicate_sources`, delegates link evaluation to `_evaluate_all_links`, computes sorted `spec_without_code` and `code_without_spec`, and returns the audit dict. |
| `reconcile_manifest` | `(unit_name: Any, target_src_root: Any, manifest: Any, actual_hashes: Any, has_duplicate_source: bool = False, ext: str = ".py") -> dict[str, Any]` | SPEC-LNK-04 | `5 / 1 / 22` | Validates `unit_name`, `target_src_root`, `actual_hashes` (4 SHA-256 fields), strict `bool` `has_duplicate_source`, and `manifest` (`None` or `dict`). When `manifest is None or manifest == {}` (`not manifest`), short-circuits with `recorded_shipped_path = None`, `path_mismatch = False`, `drifted_hashes = []`. Otherwise normalizes `manifest.get("shipped_path")`, checks `path_mismatch`, and calls `_collect_hash_drift`. Classifies `status` via `_classify_manifest_status` and returns reconciliation dict. |
| `build_review_diagnostic` | `(finding: Any) -> dict[str, Any]` | SPEC-LNK-05 | `6 / 1 / 21` | Validates `finding` dict (`kind`, `unit`, `path`, optional `detail` dict), resolves `subject` from `_DIAGNOSTIC_TEMPLATES`, formats `where`/`why`/`how`/`next`, builds minimal `patch` via `_build_patch`, and returns diagnostic dict. |
| `build_link_review_envelope` | `(unit_name: Any, target_src_root: Any, link_audit: Any, manifest_result: Any, extra_findings: Any = None, unchecked_scope: Any = None, schema_version: str = "1.0.0") -> dict[str, Any]` | SPEC-LNK-06 | `4 / 1 / 18` | Coerces `extra_findings` (`None` -> `[]`; non-`list` -> `ValueError`) and `unchecked_scope` (`None` -> `[]`). Concatenates findings in exact order: `_collect_link_findings` -> `_collect_manifest_findings` -> `extra_findings`. Converts each via `build_review_diagnostic` + `_to_envelope_finding`, and returns `fact_envelope_core.normalize_envelope(ENVELOPE_SOURCE, schema_version, checked, unchecked, env_findings)`. |

## 4. Exact Function List Lock ("法") — Internal Helpers (15 Helpers)

Total module functions: **6 public + 15 internal = 21 functions** (includes `_to_envelope_finding` and `_evaluate_all_links` so every function stays strictly well under `CC <= 6`, `nesting <= 3`, and `non-empty lines <= 25`).

| Helper | Exact Signature | Est. CC / Nesting / Lines | Responsibility |
| --- | --- | --- | --- |
| `_validate_unit_name` | `(unit_name: Any) -> str` | `2 / 1 / 5` | Strips via `require_non_empty_str(unit_name, "unit_name")` and validates `_UNIT_NAME_RE.fullmatch`. Raises `ValueError` if invalid. |
| `_normalize_rel_root` | `(target_src_root: Any) -> str` | `5 / 1 / 8` | Strips whitespace and trailing `/`, validates `_REL_ROOT_RE.fullmatch(stripped)` (rejecting leading `/`, `\`, `:`, double `//`, empty), and rejects any `.` or `..` segment via `any(seg in (".", "..") for seg in stripped.split("/"))`. |
| `_normalize_str_set` | `(items: Any, field_name: str) -> set[str]` | `3 / 1 / 6` | Validates `items` is a `list` and strips every element via `require_non_empty_str`. Returns `set[str]`. |
| `_find_duplicate_sources` | `(unit_dir_files: Any, expected_filename: str) -> list[str]` | `4 / 2 / 10` | Validates `unit_dir_files` is a `list` of non-empty strings; returns sorted unique entries whose normalized basename equals `expected_filename`. |
| `_link_failure_reason` | `(sid: str, parsed: dict[str, str], unit_name: str, expected_module: str, spec_set: set[str], symbol_set: set[str]) -> str \| None` | `5 / 1 / 10` | Returns `"unknown_spec_id"`, `"target_mismatch"`, `"unknown_symbol"`, or `None` for a syntactically valid parsed FQN link. |
| `_evaluate_single_link` | `(link: Any, unit_name: str, expected_module: str, spec_set: set[str], symbol_set: set[str], expected_path: str) -> tuple[dict[str, str] \| None, dict[str, str] \| None]` | `4 / 1 / 15` | Validates `link` dict (`spec_id`, `fqn`), parses FQN (catching `ValueError` as `"invalid_fqn_syntax"`), checks `_link_failure_reason`, and returns `(valid_entry, None)` or `(None, broken_entry)`. |
| `_evaluate_all_links` | `(fqn_links: Any, unit_name: str, expected_module: str, spec_set: set[str], symbol_set: set[str], expected_path: str) -> tuple[list[dict[str, str]], list[dict[str, str]], set[str], set[str]]` | `5 / 2 / 16` | Validates `fqn_links` is a `list`, loops `_evaluate_single_link`, accumulates `(valid_links, broken_fqn_links, linked_specs, linked_symbols)`. Keeps `audit_unit_links` well under 25 lines. |
| `_validate_actual_hashes` | `(actual_hashes: Any) -> dict[str, str]` | `5 / 2 / 11` | Validates `actual_hashes` is a `dict` containing all 4 keys in `MANIFEST_HASH_FIELDS`, each matching `_SHA256_RE`. Returns clean `{field: sha}` dict. |
| `_normalize_manifest_path` | `(raw_path: Any) -> str \| None` | `3 / 1 / 6` | If `raw_path` is a non-empty `str`, strips whitespace, removes leading `"./"`, and strips trailing `"/"`; otherwise returns `None`. |
| `_collect_hash_drift` | `(manifest: dict[str, Any], clean_hashes: dict[str, str]) -> list[dict[str, str]]` | `4 / 2 / 9` | Iterates `MANIFEST_HASH_FIELDS`; treats missing or non-string `manifest.get(field)` as `""`; appends `{"field": field, "recorded": rec, "actual": actual}` whenever `rec != actual`. |
| `_classify_manifest_status` | `(is_missing: bool, has_duplicate: bool, path_mismatch: bool, has_hash_drift: bool) -> str` | `5 / 1 / 10` | Priority classifier returning `"missing_manifest"`, `"duplicate_source"`, `"path_drift"`, `"hash_drift"`, or `"clean"`. |
| `_build_patch` | `(kind: str, unit: str, path: str, detail: dict[str, Any]) -> dict[str, Any]` | `1 / 0 / 15` | Data-driven patch builder returning `{"op", "path", "value"}` for each of the 8 `SUPPORTED_FINDING_KINDS`. |
| `_collect_link_findings` | `(unit: str, link_audit: Any) -> list[dict[str, Any]]` | `6 / 2 / 22` | Validates `link_audit` is a `dict`. Emits raw findings in exact order: (1) `duplicate_sources` (`path=dup`, `detail={"duplicate_path": dup, "expected_path": expected_shipped_path}`), (2) `spec_without_code` (`path=f"units/{unit}/spec.md"`, `detail={"spec_id": sid}`), (3) `code_without_spec` (`path=expected_shipped_path`, `detail={"symbol": sym}`), (4) `broken_fqn_links` (`path=f"units/{unit}/spec.md"`, `detail=entry`). |
| `_collect_manifest_findings` | `(unit: str, manifest_result: Any) -> list[dict[str, Any]]` | `5 / 2 / 18` | Validates `manifest_result` is a `dict`. Emits raw findings with `path=f"units/{unit}/.build_manifest.json"` in exact order: (1) `missing_manifest` when `status == "missing_manifest"` (`detail={"expected_path": expected_shipped_path}`), (2) `path_drift` when `path_mismatch is True` (`detail={"expected_path": expected_shipped_path}`), (3) `hash_drift` for each item in `drifted_hashes` (`detail=entry`). |
| `_to_envelope_finding` | `(diag: dict[str, Any]) -> dict[str, Any]` | `1 / 0 / 12` | Maps a `build_review_diagnostic` dict to a `fact_envelope_core` finding dict: `logical_id = diag["logical_id"]`, `summary = f"{diag['where']}: {diag['why']}"` (omits `content` so `fact_envelope_core.compute_fingerprint` hashes `summary`), `evidence = {k: diag[k] for k in ("kind", "unit", "where", "why", "how", "next", "patch")}`, `confirmed_by = "rule"`, `status = "open"`. |

## 5. Exact Deterministic `product-review` Template Contract

| `kind` | `subject_key` (fallback) | `logical_id` | `why` | `how` | `next` | `patch` (`op`, `path`, `value`) |
| --- | --- | --- | --- | --- | --- | --- |
| `missing_manifest` | `None` (`"manifest"`) | `link_review:{unit}:missing_manifest:manifest` | `Unit '{unit}' is missing .build_manifest.json for hash and path verification.` | `Run zhiyi build to generate units/{unit}/.build_manifest.json with current hashes.` | `zhiyi build && zhiyi verify --only review` | `{"op": "add", "path": "units/{unit}/.build_manifest.json", "value": {"unit": unit, "shipped_path": detail.get("expected_path", path)}}` |
| `hash_drift` | `"field"` (`"shipped_sha256"`) | `link_review:{unit}:hash_drift:{subject}` | `Manifest hash '{subject}' for unit '{unit}' does not match the actual file SHA-256.` | `Re-run zhiyi build or update '{subject}' in units/{unit}/.build_manifest.json to the actual SHA-256.` | `zhiyi build && zhiyi verify --only review` | `{"op": "replace", "path": "units/{unit}/.build_manifest.json#/{subject}", "value": detail.get("actual", "")}` |
| `path_drift` | `None` (`"shipped_path"`) | `link_review:{unit}:path_drift:shipped_path` | `Manifest shipped_path for unit '{unit}' does not match the configured target_src_root path.` | `Update shipped_path in units/{unit}/.build_manifest.json to the expected target_src_root path.` | `zhiyi build && zhiyi verify --only review` | `{"op": "replace", "path": "units/{unit}/.build_manifest.json#/shipped_path", "value": detail.get("expected_path", path)}` |
| `duplicate_source` | `"duplicate_path"` (`path`) | `link_review:{unit}:duplicate_source:{subject}` | `Duplicate source file '{subject}' exists in units/{unit}/ alongside target_src_root.` | `Remove duplicate source '{subject}' and keep only the single source under target_src_root.` | `zhiyi verify --only review` | `{"op": "remove", "path": detail.get("duplicate_path", path), "value": None}` |
| `spec_without_code` | `"spec_id"` (`"unknown"`) | `link_review:{unit}:spec_without_code:{subject}` | `Spec requirement '{subject}' in unit '{unit}' has no valid FQN link to a code symbol.` | `Implement the code symbol and add a valid FQN link for '{subject}' in {path}.` | `zhiyi verify --only review` | `{"op": "add", "path": path, "value": {"spec_id": detail.get("spec_id", ""), "unit": unit}}` |
| `code_without_spec` | `"symbol"` (`"unknown"`) | `link_review:{unit}:code_without_spec:{subject}` | `Code symbol '{subject}' in unit '{unit}' is not linked to any spec requirement.` | `Add a numbered spec requirement in units/{unit}/spec.md or remove orphan symbol '{subject}'.` | `zhiyi verify --only review` | `{"op": "add", "path": "units/{unit}/spec.md", "value": {"symbol": detail.get("symbol", ""), "unit": unit}}` |
| `broken_fqn_link` | `"fqn"` (`"unknown"`) | `link_review:{unit}:broken_fqn_link:{subject}` | `Logical FQN link '{subject}' in unit '{unit}' is broken or unresolved.` | `Fix FQN link '{subject}' in {path} to reference a valid spec_id, target, and symbol.` | `zhiyi verify --only review` | `{"op": "replace", "path": path, "value": {"spec_id": detail.get("spec_id", ""), "fqn": f"unit:{unit}::<symbol>"}}` |
| `missing_doc_map_entry` | `"doc_path"` (`"structure_map.md"`) | `link_review:{unit}:missing_doc_map_entry:{subject}` | `Unit '{unit}' is missing a corresponding entry in '{subject}'.` | `Register unit '{unit}' and its target_src_root path in '{subject}'.` | `zhiyi verify --only review` | `{"op": "add", "path": detail.get("doc_path", "structure_map.md"), "value": {"unit": unit, "path": path}}` |

For every kind, `where` is `f"{path} ({unit})"`.

## 6. Edge-Case & Python Pitfall Guardrails

1. **Unhashable values**: Check `isinstance(kind, str)` (via `require_non_empty_str`) before `kind not in SUPPORTED_FINDING_KINDS` so `list`/`dict` inputs raise `ValueError`, never `TypeError`.
2. **Strict `bool` check**: `reconcile_manifest` checks `type(has_duplicate_source) is not bool` (rejecting `1`, `0`, `"true"` with `ValueError`).
3. **Missing manifest short-circuit**: In `reconcile_manifest`, once `manifest` is validated as `None` or `dict`, a single `if not manifest:` branch short-circuits `recorded_shipped_path = None`, `path_mismatch = False`, `drifted_hashes = []` (keeping `CC = 5`). In `_collect_hash_drift`, any missing or non-string `manifest.get(field)` is coerced to `""`.
4. **No hardcoded `target_src_root`**: `resolve_unit_source_path`, `audit_unit_links`, `reconcile_manifest`, and `build_link_review_envelope` derive all source paths and module names exclusively from the caller-supplied `target_src_root`.
5. **Regex-based `CC <= 6` simplification**: `parse_logical_fqn` uses anchored `_UNIT_FQN_RE` and `_MODULE_FQN_RE` (`CC = 3`), and `_normalize_rel_root` uses anchored `_REL_ROOT_RE` plus a `.`/`..` segment check (`CC = 5`), eliminating multi-branch manual parsing.
6. **Exact `FactEnvelope` contract**: `build_link_review_envelope` coerces `extra_findings=None` and `unchecked_scope=None` to `[]`, rejects non-`list` `extra_findings` with `ValueError`, converts each diagnostic via `_to_envelope_finding` (omitting `content` so `compute_fingerprint` hashes `summary`), and delegates envelope assembly to `fact_envelope_core.normalize_envelope`.
7. **Non-mutating pure functions**: None of the functions mutate caller-supplied dicts or lists.

## 7. Spec Traceability Matrix

| Spec | Covered By |
| --- | --- |
| SPEC-LNK-01 | `parse_logical_fqn`, `_UNIT_FQN_RE`, `_MODULE_FQN_RE` |
| SPEC-LNK-02 | `resolve_unit_source_path`, `_validate_unit_name`, `_normalize_rel_root`, `_REL_ROOT_RE`, `_EXT_RE` |
| SPEC-LNK-03 | `audit_unit_links`, `_normalize_str_set`, `_find_duplicate_sources`, `_evaluate_all_links`, `_evaluate_single_link`, `_link_failure_reason` |
| SPEC-LNK-04 | `reconcile_manifest`, `_validate_actual_hashes`, `_normalize_manifest_path`, `_collect_hash_drift`, `_classify_manifest_status` |
| SPEC-LNK-05 | `build_review_diagnostic`, `_build_patch`, `_DIAGNOSTIC_TEMPLATES` |
| SPEC-LNK-06 | `build_link_review_envelope`, `_collect_link_findings`, `_collect_manifest_findings`, `_to_envelope_finding`, `fact_envelope_core.normalize_envelope` |
