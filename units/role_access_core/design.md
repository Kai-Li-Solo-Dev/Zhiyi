# Unit Design: `role_access_core`

- **Unit**: `role_access_core` (Layer 1 — System Core, `#7` in DAG)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib + Layer-0 dependency only, zero I/O)**:
  - `copy`, `re`, `typing.Any`
  - `from zhiyi.core.fact_envelope_core import require_non_empty_str`
- **Complexity Budget (strict)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function (all locked functions target `CC <= 5`, `nesting <= 2`, `lines <= 19`)
- **Function Count**: 6 public functions + 15 internal helpers = **21 total functions**

## 1. Module Constants (Exact Lock)

| Constant | Value / Definition | Purpose |
| --- | --- | --- |
| `CANONICAL_ROLES` | `frozenset({"maintainer", "overall_auditor", "architect", "co_auditor", "code_builder"})` | Five canonical roles (SPEC-ROLE-01) |
| `OVERALL_AUDITOR_MODES` | `frozenset({"gate_map", "gate_diff"})` | Required explicit modes for `overall_auditor` (SPEC-ROLE-01) |
| `KNOWN_ARTIFACTS` | `frozenset({"acceptance", "cases", "catalog", "catalog_unit_slice", "conversation_history", "decisions", "design", "diff_slice", "guard_scope", "product_code", "prompt_fn", "spec", "structure_map", "upstream_signatures", "zhiyienv", "zhiyilink", "zhiyimap_diff"})` | Complete universe of 17 artifact classes (SPEC-ROLE-02, SPEC-ROLE-03, SPEC-ROLE-07) |
| `SIGNED_EFFECTIVE_STATUSES` | `frozenset({"confirmed", "rejected", "waived"})` | Aligned 100% verbatim with `decision_ledger_core._SIGNED_STATUSES` (SPEC-ROLE-06) |
| `VALID_EFFECTIVE_STATUSES` | `frozenset({"open", "confirmed", "rejected", "waived", "stale", "archived"})` | Aligned 100% verbatim with `decision_ledger_core._VALID_EFFECTIVE_STATUSES` (SPEC-ROLE-06) |
| `_SIGNED_VISIBILITY_MODES` | `frozenset({"signed_non_stale_unit", "signed_non_stale"})` | Decision visibility modes restricted to signed non-stale entries |
| `_SOURCE_TO_ARTIFACT` | `{"zhiyimap": "catalog", "zhiyimap_diff": "zhiyimap_diff", "zhiyilink": "zhiyilink", "zhiyienv": "zhiyienv", "guard_scope": "guard_scope"}` | Canonical `FactEnvelope.source` -> artifact class mapping (SPEC-ROLE-05) |
| `_PROMPT_FN_RE` | `re.compile(r"\Aprompt_[A-Za-z0-9_]+\.txt\Z", re.ASCII)` | Case-sensitive exact basename match for `"prompt_fn"` (SPEC-ROLE-07) |
| `_PATH_PATTERNS` | Ordered tuple of `(re.Pattern[str], str)` matched against `basename.lower()` via `.fullmatch()` (ASCII): `r"\Acases(?:_[^/]+)?\.json\Z"` -> `"cases"`, `r"\Acatalog\.json\Z"` -> `"catalog"`, `r"\Adecisions\.json\Z"` -> `"decisions"`, `r"\Aacceptance\.json\Z"` -> `"acceptance"`, `r"\Astructure_map\.md\Z"` -> `"structure_map"`, `r"\Adesign\.md\Z"` -> `"design"`, `r"\Aspec\.md\Z"` -> `"spec"`, `r"\Azhiyilink(?:_[^/]+)?\.json\Z"` -> `"zhiyilink"`, `r"\Azhiyienv(?:_[^/]+)?\.json\Z"` -> `"zhiyienv"`, `r"\Azhiyimap_diff(?:_[^/]+)?\.json\Z"` -> `"zhiyimap_diff"` | Case-insensitive filename-to-artifact classification for all non-`prompt_fn` artifacts (SPEC-ROLE-07) |
| `_ROLE_POLICIES` | `dict[tuple[str, str], dict[str, Any]]` keyed by `(role, mode)` for all 6 `(role, mode)` pairs; `forbidden_artifacts` computed as `sorted(KNOWN_ARTIFACTS - set(allowed))` | Single immutable policy table (SPEC-ROLE-02) |

### `_ROLE_POLICIES` Exact Policy Matrix

| `(role, mode)` | `allowed_artifacts` | `conversation_history` | `read_only` | `tools_disabled` | `empty_temp_dir` | `single_turn_no_retry` | `decision_visibility` | `catalog_scope` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `("maintainer", "default")` | `["acceptance", "catalog", "conversation_history", "decisions", "spec", "structure_map", "zhiyienv", "zhiyilink"]` | `True` | `False` | `False` | `False` | `False` | `"all"` | `"full"` |
| `("overall_auditor", "gate_map")` | `["acceptance", "decisions", "spec", "structure_map"]` | `False` | `True` | `False` | `False` | `False` | `"all"` | `"none"` |
| `("overall_auditor", "gate_diff")` | `["decisions", "diff_slice", "guard_scope", "spec", "structure_map", "zhiyienv", "zhiyilink", "zhiyimap_diff"]` | `False` | `True` | `False` | `False` | `False` | `"all"` | `"diff_only"` |
| `("architect", "default")` | `["catalog_unit_slice", "conversation_history", "decisions", "spec"]` | `True` | `False` | `False` | `False` | `False` | `"signed_non_stale_unit"` | `"unit_slice"` |
| `("co_auditor", "default")` | `["cases", "catalog_unit_slice", "decisions", "design", "spec"]` | `False` | `True` | `False` | `False` | `False` | `"signed_non_stale"` | `"unit_slice"` |
| `("code_builder", "default")` | `["prompt_fn", "upstream_signatures"]` | `False` | `True` | `True` | `True` | `True` | `"none"` | `"none"` |

## 2. Locked Public API (6 Functions)

| # | Function | Signature | Spec | Est. CC / Nesting / Lines | Contract Summary |
| --- | --- | --- | --- | --- | --- |
| 1 | `get_role_policy` | `(role: Any, mode: Any = None) -> dict[str, Any]` | SPEC-ROLE-01, 02 | `1 / 0 / 3` | Delegates `(role, mode)` validation to `_resolve_role_mode(role, mode)` and returns `copy.deepcopy(_ROLE_POLICIES[(clean_role, clean_mode)])`. Raises `ValueError` on any invalid/unhashable input. |
| 2 | `is_artifact_allowed` | `(role: Any, artifact_class: Any, mode: Any = None) -> bool` | SPEC-ROLE-03 | `1 / 0 / 4` | Calls `get_role_policy(role, mode)` and `_require_exact_str(artifact_class, "artifact_class")`; returns `artifact_class in policy["allowed_artifacts"]` (unknown -> `False`). |
| 3 | `slice_catalog_for_role` | `(role: Any, catalog: Any, unit_id: Any = None, mode: Any = None) -> dict[str, Any]` | SPEC-ROLE-04 | `4 / 1 / 12` | Validates policy and `isinstance(catalog, dict)` (else `ValueError`). `"full"` -> `copy.deepcopy(catalog)`; `"unit_slice"` -> `_extract_unit_catalog_slice(catalog, unit_id)`; `"none"`/`"diff_only"` -> `{}` (still validates optional `unit_id` if provided). |
| 4 | `slice_envelope_for_role` | `(role: Any, envelope: Any, unit_id: Any = None, changed_files: Any = None, mode: Any = None) -> dict[str, Any]` | SPEC-ROLE-05 | `4 / 1 / 19` | Validates policy, envelope structure, optional `unit_id`, and optional `changed_files`. Maps `source` via `_SOURCE_TO_ARTIFACT`; if unmapped or disallowed, returns `{}`. Otherwise returns deep-copied envelope (`source`, optional `schema_version`, `checked_scope`, `unchecked_scope`, filtered `findings`). |
| 5 | `slice_decisions_for_role` | `(role: Any, reconciled_entries: Any, unit_id: Any = None, mode: Any = None) -> list[dict[str, Any]]` | SPEC-ROLE-06 | `4 / 1 / 12` | Validates policy, `reconciled_entries`, and `unit_id` (required when `decision_visibility == "signed_non_stale_unit"`). Returns deep-copied list of entries where `_decision_visible_for_policy(entry, visibility, clean_unit)` is `True`. |
| 6 | `validate_dispatch_boundary` | `(role: Any, artifact_map: Any, file_paths: Any = None, mode: Any = None) -> dict[str, Any]` | SPEC-ROLE-07 | `5 / 1 / 14` | Validates `artifact_map` is `dict` and `file_paths` is `None` or `list` (else raises `ValueError`). Resolves policy (catching `ValueError` to return fail-closed `{"allowed": False, "violations": ["invalid_role_or_mode"], "sanitized_keys": []}`). Checks keys and paths, returning `{"allowed": not violations, "violations": violations, "sanitized_keys": sanitized}`. |

## 3. Locked Internal Helpers (15 Helpers)

| # | Helper | Signature | Est. CC / Nesting / Lines | Responsibility |
| --- | --- | --- | --- | --- |
| 1 | `_require_exact_str` | `(value: Any, field_name: str) -> str` | `4 / 1 / 4` | Validates `isinstance(value, str)`, `value != ""`, and `value == value.strip()` (rejects empty strings, leading/trailing whitespace, `\n`, `\r`, and non-strings with `ValueError`). Reused by `is_artifact_allowed`, `_check_artifact_keys`, and `_normalize_path`. |
| 2 | `_resolve_role_mode` | `(role: Any, mode: Any) -> tuple[str, str]` | `5 / 2 / 11` | Checks `isinstance(role, str)` and `role in CANONICAL_ROLES`. For `overall_auditor`, requires `isinstance(mode, str)` and `mode in OVERALL_AUDITOR_MODES`. For other roles, accepts `mode is None` or `mode == "default"` (returns `"default"`). Raises `ValueError` otherwise. |
| 3 | `_normalize_optional_unit_id` | `(unit_id: Any, required: bool = False) -> str \| None` | `3 / 2 / 6` | If `unit_id is None`, raises `ValueError("unit_id is required")` when `required=True` else returns `None`; otherwise returns `require_non_empty_str(unit_id, "unit_id")`. |
| 4 | `_normalize_path` | `(raw_path: Any) -> str` | `4 / 1 / 9` | Validates via `_require_exact_str(raw_path, "path")` (NOT `require_non_empty_str`, so trailing `\n`/`\r` and surrounding whitespace raise `ValueError`). Replaces `\` -> `/`, collapses repeated `/` via `re.sub(r"/+", "/", ...)`, strips leading `./` with `while norm.startswith("./"): norm = norm[2:]`. If `not norm` (e.g., `"./"` or `"././"`), raises `ValueError("path must not be empty")`. |
| 5 | `_normalize_changed_files` | `(changed_files: Any) -> frozenset[str] \| None` | `3 / 1 / 6` | Returns `None` if `changed_files is None`; raises `ValueError` if not `list`; returns `frozenset(_normalize_path(p) for p in changed_files)`. |
| 6 | `_extract_unit_catalog_slice` | `(catalog: dict[str, Any], unit_id: Any) -> dict[str, Any]` | `4 / 1 / 14` | Requires `clean_unit = _normalize_optional_unit_id(unit_id, required=True)`. Requires `catalog.get("units")` to be `dict`. Missing unit returns `{"unit_id": clean_unit, "interfaces": [], "importers": [], "env_vars": [], "spec": None}`; non-dict unit raises `ValueError`; otherwise projects deep-copied `interfaces`/`importers`/`env_vars`/`spec`. |
| 7 | `_validate_envelope_structure` | `(envelope: Any) -> tuple[str, dict[str, Any]]` | `5 / 2 / 10` | Validates `isinstance(envelope, dict)`, `source = require_non_empty_str(envelope.get("source"), "envelope.source")`, list types for `checked_scope`, `unchecked_scope`, `findings`, and `dict` type for every finding. Returns `(source, envelope)`. |
| 8 | `_matches_changed_files` | `(evidence: dict[str, Any], changed_set: frozenset[str]) -> bool` | `5 / 1 / 9` | Extracts `raw = evidence.get("file") if "file" in evidence else evidence.get("path")`. If `raw` is missing, non-`str`, or fails `_normalize_path(raw)` (`ValueError`), returns `False` (never raises). Otherwise returns `norm in changed_set`. |
| 9 | `_finding_matches_filters` | `(finding: dict[str, Any], unit_id: str \| None, changed_set: frozenset[str] \| None) -> bool` | `4 / 1 / 8` | Extracts `evidence = finding.get("evidence")`. If not `isinstance(evidence, dict)`: returns `unit_id is None and changed_set is None` (returns `False` when any filter is active, never raises). If `unit_id is not None` and `evidence.get("unit_id") != unit_id`: returns `False`. If `changed_set is not None`: returns `_matches_changed_files(evidence, changed_set)`. Otherwise returns `True`. |
| 10 | `_validate_reconciled_entries` | `(entries: Any) -> list[dict[str, Any]]` | `5 / 2 / 11` | Validates `isinstance(entries, list)`, each item is `dict` with valid non-empty `id` and `scope`, and exact `effective_status` string in `VALID_EFFECTIVE_STATUSES`. Raises `ValueError` on any violation. |
| 11 | `_decision_visible_for_policy` | `(entry: dict[str, Any], visibility: str, unit_id: str \| None) -> bool` | `5 / 1 / 8` | Returns `False` if `visibility == "none"` or `effective_status == "archived"`; returns `False` if `visibility in _SIGNED_VISIBILITY_MODES` and `effective_status not in SIGNED_EFFECTIVE_STATUSES`; if `unit_id is not None`, checks `entry["scope"].strip() in {unit_id, f"unit:{unit_id}", "global"}`. |
| 12 | `_check_artifact_keys` | `(artifact_map: dict[str, Any], allowed_set: frozenset[str]) -> tuple[list[str], list[str]]` | `5 / 2 / 13` | Validates every key via `_require_exact_str(k, "artifact_map key")`, sorts keys, partitions into `sanitized_keys` (in `allowed_set`) vs `violations` (`forbidden_artifact:<k>` if in `KNOWN_ARTIFACTS` else `unknown_artifact:<k>`). |
| 13 | `_classify_path_artifact` | `(norm_path: str) -> str \| None` | `4 / 2 / 8` | Extracts `base = norm_path.rsplit("/", 1)[-1]`. First checks `_PROMPT_FN_RE.fullmatch(base)` (case-sensitive -> `"prompt_fn"`). Then matches `_PATH_PATTERNS` against `base.lower()` (case-insensitive) and returns the first match or `None`. |
| 14 | `_is_path_permitted` | `(norm_path: str, role: str, allowed_set: frozenset[str]) -> bool` | `5 / 1 / 11` | Rejects trailing `/` (`norm_path.endswith("/")`) or empty basename (`norm_path.rsplit("/", 1)[-1] == ""`). Checks `segments = norm_path.lower().split("/")` and rejects `".."` or `".zhiyi"` for ALL roles. For `code_builder`: permits ONLY top-level relative paths (`"/" not in norm_path`) classified as `"prompt_fn"`. For other roles: if `_classify_path_artifact(norm_path)` is `None`, returns `True`; else requires it to be in `allowed_set`. |
| 15 | `_check_file_paths` | `(file_paths: list[Any] \| None, role: str, allowed_set: frozenset[str]) -> list[str]` | `4 / 2 / 8` | Returns `[]` if `file_paths is None`. Normalizes each path via `_normalize_path` and collects `f"forbidden_path:{norm}"` whenever `_is_path_permitted(norm, role, allowed_set)` is `False`. |

## 4. Edge-Case & Python Pitfall Guardrails

1. **Unhashable inputs**: Every set/dict lookup (`role`, `mode`, `artifact_class`, `effective_status`) MUST check `isinstance(x, str)` first so lists/dicts/sets raise `ValueError` rather than `TypeError: unhashable type`.
2. **Exact string matching & trailing-newline guardrail**: `_require_exact_str` rejects empty strings, leading/trailing spaces, `\t`, `\r`, and `\n` with `ValueError`. `_normalize_path` MUST call `_require_exact_str` (NEVER `require_non_empty_str`, which strips `\n`) so `"prompt_foo.txt\n"` raises `ValueError` instead of being silently accepted.
3. **Relative `./` loop & empty-result rejection**: `_normalize_path` strips repeated `./` prefixes via `while norm.startswith("./"): norm = norm[2:]` and raises `ValueError` if the resulting string is empty (e.g., `"./"` or `"././"`).
4. **Case-variant & trailing-slash path bypasses**:
   - `_is_path_permitted` rejects trailing `/` or empty basename (e.g., `"catalog.json/"`) and checks `norm_path.lower().split("/")` for `".."` and `".zhiyi"` (blocking `".ZHIYI/decisions.json"`).
   - `_classify_path_artifact` matches `_PROMPT_FN_RE` case-sensitively (`prompt_foo.txt` only), while matching all other `_PATH_PATTERNS` against `basename.lower()` (blocking `"Cases_foo.JSON"` for `architect` and `code_builder`).
5. **Graceful non-raising evidence filtering**: In `_finding_matches_filters` and `_matches_changed_files`, a finding with non-dict `evidence` or missing/non-string/unnormalizable `evidence["file"]`/`evidence["path"]` returns `False` when filtering is active (never raises). When neither `unit_id` nor `changed_files` is provided, all findings pass.
6. **Builder zero-access defense-in-depth**:
   - `slice_catalog_for_role("code_builder", ...)` -> `{}`
   - `slice_envelope_for_role("code_builder", ...)` -> `{}` (even for `zhiyimap_diff`, `zhiyilink`, `zhiyienv`, `guard_scope`)
   - `slice_decisions_for_role("code_builder", ...)` -> `[]` (even for signed decisions)
   - `validate_dispatch_boundary("code_builder", ...)` -> permits ONLY `prompt_fn` + `upstream_signatures` keys and top-level case-sensitive `prompt_<ident>.txt` paths.
7. **No mutable state leakage**: Every returned dict/list is constructed via `copy.deepcopy` so mutating outputs never affects `_ROLE_POLICIES` or caller inputs.
8. **Deterministic ordering**: `allowed_artifacts`, `forbidden_artifacts`, `sanitized_keys`, and artifact-key `violations` are sorted lexicographically; path violations follow `file_paths` input order; sliced decisions and findings preserve input order.

## 5. Complexity Budget Verification

- Maximum estimated `CC` across all 21 functions: **5** (strictly below `<= 6` ceiling!).
- Maximum estimated `nesting`: **2** (ceiling `<= 3`).
- Maximum estimated `non-empty lines`: **19** (`slice_envelope_for_role`; ceiling `<= 25`).

## 6. Spec Traceability Matrix

| Spec | Covered By |
| --- | --- |
| SPEC-ROLE-01 | `get_role_policy`, `_resolve_role_mode`, `CANONICAL_ROLES`, `OVERALL_AUDITOR_MODES` |
| SPEC-ROLE-02 | `get_role_policy`, `_ROLE_POLICIES`, `KNOWN_ARTIFACTS` |
| SPEC-ROLE-03 | `is_artifact_allowed`, `get_role_policy`, `_require_exact_str` |
| SPEC-ROLE-04 | `slice_catalog_for_role`, `_extract_unit_catalog_slice`, `_normalize_optional_unit_id` |
| SPEC-ROLE-05 | `slice_envelope_for_role`, `_validate_envelope_structure`, `_normalize_changed_files`, `_normalize_path`, `_finding_matches_filters`, `_matches_changed_files` |
| SPEC-ROLE-06 | `slice_decisions_for_role`, `_validate_reconciled_entries`, `_decision_visible_for_policy`, `SIGNED_EFFECTIVE_STATUSES`, `VALID_EFFECTIVE_STATUSES` |
| SPEC-ROLE-07 | `validate_dispatch_boundary`, `_check_artifact_keys`, `_check_file_paths`, `_is_path_permitted`, `_classify_path_artifact`, `_normalize_path`, `_require_exact_str` |
| SPEC-ROLE-08 | All 21 functions (pure stdlib + `copy.deepcopy`, zero I/O) |
