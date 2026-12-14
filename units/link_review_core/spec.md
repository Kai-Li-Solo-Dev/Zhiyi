# Unit Spec: `link_review_core`

- **Unit**: `link_review_core` (Layer 1 — System Core, #11 in DAG)
- **Language**: Python 3.11+ (stdlib only, zero I/O, zero network, zero subprocess, zero env I/O)
- **Dependencies**: `fact_envelope_core`
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Provide deterministic, zero-I/O verification for logical FQN spec-to-code links, parameterized `target_src_root` single-source enforcement (`#127`, `#154`), `.build_manifest.json` hash and path reconciliation (`#127`), and zero-LLM rule-template `product-review` diagnostic patches (`zhiyi verify --only review`) wrapped as a `FactEnvelope`.

## Numbered Requirements

- **SPEC-LNK-01 (Logical FQN Parsing & Validation)**:
  - `parse_logical_fqn(fqn)` accepts a non-empty string representing either:
    - Unit-scoped FQN: `unit:<unit_name>::<symbol>` where `<unit_name>` matches `^[a-z][a-z0-9_]*$`.
    - Module-scoped FQN: `<module_path>::<symbol>` where `<module_path>` is a dot- or slash-separated identifier path (`^[A-Za-z_][A-Za-z0-9_]*(?:[./][A-Za-z_][A-Za-z0-9_]*)*$`).
  - `<symbol>` MUST match `^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$` (supports top-level functions and dotted `Class.method` names).
  - Leading/trailing whitespace is trimmed; internal whitespace, missing or multiple `::` separators, empty parts, non-string inputs, or invalid identifiers MUST raise `ValueError`.
  - Module paths using `/` are normalized to `.` in `target` and `canonical`.
  - Returns `{"kind": "unit" | "module", "target": str, "symbol": str, "canonical": str}`.

- **SPEC-LNK-02 (Parameterized `target_src_root` Path Resolution — `#127`, `#154`)**:
  - `resolve_unit_source_path(unit_name, target_src_root, ext=".py")` MUST never hardcode `"zhiyi/core"` or `"src"`; `target_src_root` is always caller-supplied.
  - `unit_name` MUST match `^[a-z][a-z0-9_]*$`; invalid values raise `ValueError`.
  - `target_src_root` MUST be a non-empty relative POSIX path with no leading `/`, no backslashes `\`, no drive colon `:`, and no `.` or `..` traversal segments; trailing `/` is stripped. Invalid roots raise `ValueError`.
  - `ext` MUST match `^\.[A-Za-z0-9]+$` (e.g. `".py"`, `".rs"`, `".ts"`); invalid values raise `ValueError`.
  - Returns `f"{clean_root}/{clean_unit}{clean_ext}"`.

- **SPEC-LNK-03 (Single-Source & Spec↔Code FQN Link Audit — `#127`, `#154`)**:
  - `audit_unit_links(unit_name, target_src_root, spec_ids, code_symbols, fqn_links, unit_dir_files, ext=".py")` validates all inputs (non-list containers or invalid elements raise `ValueError`).
  - **Duplicate source detection**: Any entry in `unit_dir_files` whose basename equals `f"{unit_name}{ext}"` (after normalizing `\` to `/` and stripping trailing `/`) is recorded in sorted `duplicate_sources`.
  - **FQN link verification**: Each item in `fqn_links` MUST be a `dict` with non-empty string `"spec_id"` and `"fqn"`. Links are checked in order for:
    1. `invalid_fqn_syntax` (fails `parse_logical_fqn`)
    2. `unknown_spec_id` (`spec_id` not in `spec_ids`)
    3. `target_mismatch` (for `kind == "unit"`, `target != unit_name`; for `kind == "module"`, `target != f"{clean_root.replace('/', '.')}.{unit_name}"`)
    4. `unknown_symbol` (`symbol` not in `code_symbols`)
    Failed links append `{"spec_id", "fqn", "reason"}` to `broken_fqn_links`; passing links append `{"spec_id", "fqn": canonical, "symbol", "path": expected_shipped_path}` to `valid_links`.
  - **Orphan detection**:
    - `spec_without_code`: sorted `spec_ids` that have no valid link.
    - `code_without_spec`: sorted `code_symbols` that have no valid link.
  - `ok` is `True` if and only if `duplicate_sources`, `spec_without_code`, `code_without_spec`, and `broken_fqn_links` are all empty.

- **SPEC-LNK-04 (`.build_manifest.json` Hash & Path Reconciliation — `#127`)**:
  - `reconcile_manifest(unit_name, target_src_root, manifest, actual_hashes, has_duplicate_source=False, ext=".py")` performs pure-dict reconciliation with zero filesystem I/O.
  - `actual_hashes` MUST be a `dict` containing all four keys in `MANIFEST_HASH_FIELDS = ("shipped_sha256", "spec_sha256", "design_sha256", "cases_sha256")`, each a 64-character lowercase hexadecimal SHA-256 string; otherwise raise `ValueError`.
  - `has_duplicate_source` MUST be a strict `bool` (`type(v) is bool`, rejecting `int` `0`/`1`); otherwise raise `ValueError`.
  - `manifest` MUST be `None` or a `dict`; other types raise `ValueError`.
  - Compares `manifest.get("shipped_path")` (normalized by stripping leading `./` and trailing `/` when `str`) against `expected_shipped_path`, and compares each field in `MANIFEST_HASH_FIELDS` against `actual_hashes`.
  - Classifies `status` into one of exactly 5 states in deterministic priority order:
    1. `"missing_manifest"` — `manifest is None` or `manifest == {}`
    2. `"duplicate_source"` — `has_duplicate_source is True`
    3. `"path_drift"` — `path_mismatch is True`
    4. `"hash_drift"` — `drifted_hashes` is non-empty
    5. `"clean"` — otherwise
  - Even when `"duplicate_source"` or `"path_drift"` takes priority, `path_mismatch`, `drifted_hashes`, and `has_duplicate_source` MUST all remain accurately populated.
  - `ok` is `True` if and only if `status == "clean"`.

- **SPEC-LNK-05 (Deterministic `product-review` Rule-Template Diagnostics & JSON Patch)**:
  - `build_review_diagnostic(finding)` accepts a `dict` with required `"kind"` (one of 8 supported kinds: `"missing_manifest"`, `"hash_drift"`, `"path_drift"`, `"duplicate_source"`, `"spec_without_code"`, `"code_without_spec"`, `"broken_fqn_link"`, `"missing_doc_map_entry"`), valid `"unit"`, non-empty `"path"`, and optional `"detail"` (`dict` or omitted/`None`). Invalid inputs raise `ValueError`.
  - Emits a zero-LLM deterministic diagnostic dict containing exact keys:
    - `kind`, `unit`, `logical_id`, `where`, `why`, `how`, `next`
    - `patch`: `{"op": "add" | "replace" | "remove", "path": str, "value": Any}`

- **SPEC-LNK-06 (`FactEnvelope` Aggregation via `fact_envelope_core`)**:
  - `build_link_review_envelope(unit_name, target_src_root, link_audit, manifest_result, extra_findings=None, unchecked_scope=None, schema_version="1.0.0")` converts all issues from `link_audit`, `manifest_result`, and optional `extra_findings` (e.g. `missing_doc_map_entry` for `#154`) via `build_review_diagnostic`, maps each to a `confirmed_by="rule"`, `status="open"` finding, and wraps the result using `fact_envelope_core.normalize_envelope`.
  - `source` is `"link_review_core"`.
  - `checked_scope` contains `manifest:<unit>`, `src_root:<clean_root>`, and `unit:<unit>` (sorted by `normalize_envelope`).
  - `unchecked_scope` defaults to `[]` and is validated by `fact_envelope_core.normalize_envelope`.
  - None of the functions may mutate caller-supplied inputs.

## Boundaries & Non-Goals
- Pure Python stdlib + Layer-0 `fact_envelope_core`; zero file, network, subprocess, or environment variable I/O.
- Does NOT read files from disk, compute SHA-256 digests from file paths, execute `zhiyi build`, apply JSON patches, or invoke any LLM.
