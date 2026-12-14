# Unit Design: `kp_prep_design_core`

- **Unit**: `kp_prep_design_core` (Layer 1 — System Core, `#12` in DAG)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib + Layer-1 dependencies only, zero I/O)**:
  - `keyword`, `re`, `typing.Any`
  - `from zhiyi.core.fact_envelope_core import require_non_empty_str`
  - `from zhiyi.core.decision_ledger_core import evaluate_blocking_gate`
  - `from zhiyi.core.role_access_core import validate_dispatch_boundary`
- **Complexity Budget (strict)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function (all locked functions target `CC <= 6`, `nesting <= 2`, `lines <= 22`)
- **Function Count**: 6 public functions + 18 internal helpers = **24 total functions**

## 1. Module Constants (Exact Lock)

| Constant | Value / Definition | Purpose |
| --- | --- | --- |
| `DEFAULT_MAX_CC` | `6` | Default cyclomatic complexity ceiling for KP2a Function List Lock & prompt budget (SPEC-KPP-04, SPEC-KPP-06) |
| `DEFAULT_MAX_NESTING` | `3` | Default nesting depth ceiling (SPEC-KPP-04, SPEC-KPP-06) |
| `DEFAULT_MAX_LINES` | `25` | Default non-empty line ceiling per function (SPEC-KPP-04, SPEC-KPP-06) |
| `VALID_ACCEPTANCE_KINDS` | `frozenset({"executable", "paper"})` | Canonical `acceptance.json` case kinds (SPEC-KPP-02) |
| `VALID_VISIBILITIES` | `frozenset({"public", "helper"})` | Canonical function visibility tags in Function List Lock (SPEC-KPP-04) |
| `_SPEC_ID_RE` | `re.compile(r"\bSPEC-[A-Z][A-Z0-9]*-[0-9]{2,}\b", re.ASCII)` | Strict requirement ID matcher (SPEC-KPP-01) |
| `_OPEN_AMBIGUITY_RE` | `re.compile(r"\[OPEN_AMBIGUITY(?::([^\]]*))?\]", re.ASCII)` | Strict `[OPEN_AMBIGUITY]` / `[OPEN_AMBIGUITY: <topic> \| <question>]` matcher (SPEC-KPP-01) |
| `_IDENTIFIER_RE` | `re.compile(r"\A[A-Za-z_][A-Za-z0-9_]*\Z", re.ASCII)` | Strict ASCII Python identifier matcher (SPEC-KPP-04, SPEC-KPP-06) |

## 2. Locked Public API (6 Functions)

| # | Function | Signature | Spec | Est. CC / Nesting / Lines | Contract Summary |
| --- | --- | --- | --- | --- | --- |
| 1 | `parse_spec_markers` | `(spec_text: Any) -> dict[str, Any]` | SPEC-KPP-01 | `5 / 2 / 15` | Rejects non-`str` (`TypeError`) and empty/whitespace-only (`ValueError`). Normalizes `\r\n`/`\r` to `\n`, scans lines (1-indexed) with `_SPEC_ID_RE` and `_OPEN_AMBIGUITY_RE` (via `_parse_ambiguity_match`), returning `{"spec_ids", "ambiguities", "has_spec_ids", "has_open_ambiguities"}`. |
| 2 | `validate_acceptance_contract` | `(acceptance: Any, valid_spec_ids: Any = None) -> dict[str, Any]` | SPEC-KPP-02 | `5 / 1 / 21` | Rejects non-`dict` `acceptance` (`TypeError`) and invalid `valid_spec_ids` (`TypeError`/`ValueError` via `_validate_str_list`). Validates `unit` (returns `raw_unit.strip()` when valid, else `""` and appends `"missing_or_invalid_unit"`), delegates `cases` scanning to `_scan_acceptance_cases`, computes `has_executable_coverage`, `paper_only`, `pr_eligible`, and returns the contract summary dict. |
| 3 | `evaluate_kp1_prep` | `(spec_text: Any, acceptance: Any, reconciled_decisions: Any = None) -> dict[str, Any]` | SPEC-KPP-03 | `4 / 1 / 18` | Calls `parse_spec_markers`, `validate_acceptance_contract` (passing `spec_ids` when present), `decision_ledger_core.evaluate_blocking_gate([] if reconciled_decisions is None else reconciled_decisions)`, and `_collect_kp1_blocking_reasons(spec_info, acc_info, decision_gate)`. Sets `warnings = ["paper_only_acceptance"]` if `acc_info["paper_only"]` else `[]`, and returns KP1 readiness dict. |
| 4 | `validate_function_list_lock` | `(function_lock: Any, max_cc: Any = DEFAULT_MAX_CC, max_nesting: Any = DEFAULT_MAX_NESTING, max_lines: Any = DEFAULT_MAX_LINES) -> dict[str, Any]` | SPEC-KPP-04 | `6 / 2 / 22` | Rejects non-`list` `function_lock` (`TypeError`), validates ceilings via `_validate_int_min(..., 1)`. Rejects empty lock (`"empty_function_lock"`), validates each entry via `_validate_fn_lock_entry`, routes valid `(name, vis)` via bucket dict `buckets = {"public": public_fns, "helper": helper_fns}` (`if name is not None and vis is not None: buckets[vis].append(name)`), checks `"no_public_functions"`, and returns lock summary dict. |
| 5 | `validate_test_depth_contract` | `(public_functions: Any, cases_doc: Any, require_properties: Any = False) -> dict[str, Any]` | SPEC-KPP-05 | `6 / 1 / 20` | Validates `public_functions` via `_validate_str_list(..., allow_empty=False)` and uniqueness (`ValueError`), `cases_doc` is `dict` (`TypeError`), `require_properties` is `bool` (`TypeError`). Calls `_evaluate_test_cases` and `_has_property_declarations`, appends `"missing_property_tests"` if required and absent, and returns test-depth summary dict. |
| 6 | `assemble_builder_prompt` | `(function_name: Any, function_spec: Any, upstream_signatures: Any = None, extra_artifacts: Any = None, file_paths: Any = None) -> dict[str, Any]` | SPEC-KPP-06 | `5 / 1 / 17` | Validates `function_name` (`TypeError`/`ValueError` via `_is_valid_identifier`) and `function_spec` (`TypeError`), parses spec via `_parse_function_spec`, validates `upstream_signatures`, enforces `role_access_core.validate_dispatch_boundary("code_builder", ...)` via `_check_builder_boundary` (fail-closed `ValueError`), formats via `_format_builder_prompt`, and returns `{"filename", "prompt_text", "boundary"}`. |

## 3. Locked Internal Helpers (18 Helpers)

| # | Helper | Signature | Est. CC / Nesting / Lines | Responsibility |
| --- | --- | --- | --- | --- |
| 1 | `_validate_int_min` | `(value: Any, field_name: str, minimum: int) -> int` | `3 / 1 / 6` | Raises `TypeError` if `type(value) is not int` (rejects `bool`, `float`, `str`, `None`), raises `ValueError` if `value < minimum`, returns `value`. |
| 2 | `_is_non_empty_str` | `(value: Any) -> bool` | `2 / 0 / 2` | Returns `isinstance(value, str) and bool(value.strip())`. |
| 3 | `_is_valid_identifier` | `(value: Any) -> bool` | `3 / 0 / 3` | Returns `isinstance(value, str) and _IDENTIFIER_RE.fullmatch(value) is not None and not keyword.iskeyword(value)`. |
| 4 | `_validate_str_list` | `(items: Any, field_name: str, allow_empty: bool = True) -> list[str]` | `4 / 1 / 6` | Raises `TypeError` if `not isinstance(items, list)`. Raises `ValueError` if `not allow_empty and not items`. Returns `[require_non_empty_str(item, field_name) for item in items]`. |
| 5 | `_parse_ambiguity_match` | `(match: re.Match[str], line_num: int) -> dict[str, Any]` | `4 / 1 / 11` | Extracts `raw_body = (match.group(1) or "").strip()`. If `"\|"` in `raw_body`, splits once on `"\|"` and strips both `topic` and `question`; else `topic = raw_body`, `question = ""`. Defaults empty `topic` to `f"line-{line_num}"`. Returns `{"line": line_num, "topic": topic, "question": question, "raw": match.group(0)}`. |
| 6 | `_validate_acceptance_case_id_spec` | `(case: dict[str, Any], idx: int, seen_ids: set[str], valid_spec_set: frozenset[str] \| None, errors: list[str]) -> None` | `6 / 1 / 13` | Validates `case["id"]` is non-empty and not in `seen_ids` (adds trimmed id); validates `case["spec_id"]` is non-empty and (when `valid_spec_set` is not `None`) present in `valid_spec_set`. Appends deterministic error tags. |
| 7 | `_validate_acceptance_case_kind` | `(case: dict[str, Any], idx: int, errors: list[str]) -> str \| None` | `6 / 2 / 10` | Validates `kind` is `str` in `VALID_ACCEPTANCE_KINDS` (else appends `f"case[{idx}]:invalid_kind"` and returns `None`). When `kind == "executable"`, verifies `_is_non_empty_str(case.get("command"))` OR `None not in (case.get("input"), case.get("expected"))` (else appends `f"case[{idx}]:executable_missing_runner_spec"`). Returns `kind`. |
| 8 | `_scan_acceptance_cases` | `(cases: Any, valid_spec_set: frozenset[str] \| None, errors: list[str]) -> tuple[int, int, int]` | `6 / 2 / 17` | Checks `isinstance(cases, list)` (`"cases_must_be_list"`) and non-empty (`"cases_must_not_be_empty"`). Loops `enumerate(cases)`: checks `dict`, calls `_validate_acceptance_case_id_spec`, checks `description`, calls `_validate_acceptance_case_kind`, tallies via `counts: dict[str \| None, int] = {"executable": 0, "paper": 0, None: 0}`, and returns `(len(cases), counts["executable"], counts["paper"])`. |
| 9 | `_collect_kp1_blocking_reasons` | `(spec_info: dict[str, Any], acc_info: dict[str, Any], decision_gate: dict[str, Any]) -> list[str]` | `3 / 1 / 10` | Evaluates the ordered 5-tuple `((not spec_info["has_spec_ids"], "missing_spec_ids"), (spec_info["has_open_ambiguities"], "open_ambiguities"), (not acc_info["valid"], "invalid_acceptance"), (bool(decision_gate["open_ids"]), "open_decisions"), (bool(decision_gate["stale_ids"]), "stale_decisions"))` and returns `[reason for flagged, reason in checks if flagged]`. |
| 10 | `_validate_fn_budget_fields` | `(entry: dict[str, Any], idx: int, limits: dict[str, int], errors: list[str]) -> None` | `5 / 2 / 12` | Iterates `(("cc", 1, limits["max_cc"]), ("nesting", 0, limits["max_nesting"]), ("lines", 1, limits["max_lines"]))`: validates `type(val) is int and val >= minimum` (`f"fn[{idx}]:invalid_{field}"`) and `val <= limit` (`f"fn[{idx}]:{field}_exceeds_budget:{val}>{limit}"`). |
| 11 | `_validate_fn_visibility` | `(entry: dict[str, Any], idx: int, valid_name: str \| None, errors: list[str]) -> str \| None` | `5 / 1 / 9` | Determines default visibility (`"helper"` if `valid_name is not None and valid_name.startswith("_")` else `"public"`), reads `vis = entry.get("visibility", default_vis)`. If `not isinstance(vis, str) or vis not in VALID_VISIBILITIES`, appends `f"fn[{idx}]:invalid_visibility"` and returns `None`; else returns `vis`. |
| 12 | `_validate_fn_lock_entry` | `(entry: Any, idx: int, seen_names: set[str], limits: dict[str, int], errors: list[str]) -> tuple[str \| None, str \| None]` | `5 / 1 / 14` | Validates `isinstance(entry, dict)` (else appends `f"fn[{idx}]:not_a_dict"` and returns `(None, None)`). Checks `name` via `_is_valid_identifier` (`invalid_name`) and `seen_names` (`duplicate_name:{name}`), calls `_validate_fn_visibility(entry, idx, valid_name, errors)` and `_validate_fn_budget_fields(entry, idx, limits, errors)`. Returns `(valid_name, vis)` when both are non-`None`, else `(None, None)`. |
| 13 | `_has_property_declarations` | `(cases_doc: dict[str, Any]) -> bool` | `6 / 1 / 7` | Returns `True` if `cases_doc.get("property_cases") is True`. Otherwise requires `props = cases_doc.get("properties")` to be a non-empty `list` where `all(_is_non_empty_str(p.get("id") if isinstance(p, dict) else p) for p in props)`. |
| 14 | `_tally_single_test_case` | `(case: Any, idx: int, public_set: frozenset[str], normal: dict[str, int], invalid: dict[str, int], errors: list[str]) -> None` | `6 / 1 / 13` | Validates `isinstance(case, dict)` (`not_a_dict`), non-empty string `function` (`invalid_function`), and `raises` is `None` or non-empty string (`invalid_raises`). If `fn_name in public_set`, updates count via `{True: normal, False: invalid}[raises is None][fn_name] += 1`. |
| 15 | `_evaluate_test_cases` | `(cases: Any, public_set: frozenset[str], errors: list[str]) -> tuple[dict[str, dict[str, int]], list[str], list[str]]` | `6 / 2 / 20` | Initializes `normal` and `invalid` maps to `0`. If `not isinstance(cases, list)`, appends `"cases_must_be_list"`; else calls `_tally_single_test_case` per case. Loops `sorted(public_set)` to populate `coverage`, `missing_normal`, `missing_invalid`, and corresponding `errors`. Returns `(coverage, missing_normal, missing_invalid)`. |
| 16 | `_parse_function_spec` | `(function_spec: dict[str, Any]) -> tuple[str, list[str], list[str], dict[str, int]]` | `5 / 1 / 16` | Extracts `signature` (`require_non_empty_str`), `rules` (`_validate_str_list(..., allow_empty=False)`), optional `constants` (`None` or omitted defaults to `[]`), and optional `budget` (non-`dict` when not `None` raises `TypeError`; partial `budget` falls back per missing key to `DEFAULT_MAX_*`, validating each value via `_validate_int_min(..., 1)`). |
| 17 | `_check_builder_boundary` | `(filename: str, upstream: list[str], extra_artifacts: Any, file_paths: Any) -> dict[str, Any]` | `6 / 1 / 13` | Defaults `None` first (`extra = {} if extra_artifacts is None else extra_artifacts`, `paths = [] if file_paths is None else file_paths`), raising `TypeError` if `not isinstance(extra, dict)` or `not isinstance(paths, list)`. Builds `artifact_map = {**extra, "prompt_fn": filename, "upstream_signatures": upstream}`, calls `validate_dispatch_boundary("code_builder", artifact_map, file_paths=[filename, *paths])`, raises `ValueError` if `not boundary["allowed"]`, and returns `boundary`. |
| 18 | `_format_builder_prompt` | `(fn_name: str, signature: str, rules: list[str], constants: list[str], upstream: list[str], budget: dict[str, int]) -> str` | `3 / 0 / 15` | Renders the exact line-by-line template (preserved input order, single `"\n"` join, no blank lines, no trailing newline): `# Target Function: {fn_name}` -> `## Signature` -> `{signature}` (unbulleted) -> `## Complexity Budget` -> `CC <= {max_cc}, nesting <= {max_nesting}, non-empty lines <= {max_lines}` (unbulleted) -> `## Rules` -> `"- {rule}"` lines -> `## Constants` -> `"- {const}"` lines (or `"- (none)"`) -> `## Upstream Signatures` -> `"- {sig}"` lines (or `"- (none)"`). |

## 4. Exact Return Schemas

### `parse_spec_markers`
```json
{
  "spec_ids": ["SPEC-KPP-01", "SPEC-KPP-02"],
  "ambiguities": [
    {
      "line": 4,
      "topic": "case_norm",
      "question": "Should URLs be lowercased?",
      "raw": "[OPEN_AMBIGUITY: case_norm | Should URLs be lowercased?]"
    }
  ],
  "has_spec_ids": true,
  "has_open_ambiguities": true
}
```

### `validate_acceptance_contract`
```json
{
  "valid": true,
  "unit": "url_check_core",
  "total_cases": 2,
  "executable_count": 1,
  "paper_count": 1,
  "has_executable_coverage": true,
  "paper_only": false,
  "pr_eligible": true,
  "errors": []
}
```

### `evaluate_kp1_prep`
```json
{
  "ready": true,
  "blocking_reasons": [],
  "warnings": [],
  "spec_ids": ["SPEC-URL-01"],
  "open_ambiguities": [],
  "acceptance": { "...": "validate_acceptance_contract output" },
  "decision_gate": {
    "blocked": false,
    "open_ids": [],
    "stale_ids": [],
    "signed_ids": ["DEC-1"]
  }
}
```

### `validate_function_list_lock`
```json
{
  "valid": true,
  "total_functions": 2,
  "public_functions": ["parse_url"],
  "helper_functions": ["_strip_scheme"],
  "budget": {"max_cc": 6, "max_nesting": 3, "max_lines": 25},
  "errors": []
}
```

### `validate_test_depth_contract`
```json
{
  "valid": true,
  "coverage": {
    "parse_url": {"normal": 2, "invalid": 1}
  },
  "missing_normal": [],
  "missing_invalid": [],
  "has_properties": true,
  "errors": []
}
```

### `assemble_builder_prompt`
Exact line-by-line `prompt_text` template (single `"\n"` join, no blank lines, no trailing newline):
```text
# Target Function: {fn_name}
## Signature
{signature}
## Complexity Budget
CC <= {max_cc}, nesting <= {max_nesting}, non-empty lines <= {max_lines}
## Rules
- {rule_1}
## Constants
- {const_1}  # or "- (none)" when empty
## Upstream Signatures
- {sig_1}    # or "- (none)" when empty
```
Return object:
```json
{
  "filename": "prompt_parse_url.txt",
  "prompt_text": "# Target Function: parse_url\n## Signature\ndef parse_url(raw: str) -> str\n## Complexity Budget\nCC <= 6, nesting <= 3, non-empty lines <= 25\n## Rules\n- Reject empty strings with ValueError\n## Constants\n- (none)\n## Upstream Signatures\n- (none)",
  "boundary": {
    "allowed": true,
    "violations": [],
    "sanitized_keys": ["prompt_fn", "upstream_signatures"]
  }
}
```

## 5. Edge-Case & Python Pitfall Guardrails

1. **`bool` is a subclass of `int` in Python**: `_validate_int_min` and `_validate_fn_budget_fields` MUST use `type(value) is not int` so `True`/`False` are rejected rather than treated as `1`/`0`.
2. **Falsy `input` / `expected` values in `acceptance.json`**: An `executable` case with `"input": 0, "expected": ""` or `"input": [], "expected": false` is valid; runner presence MUST check `None not in (case.get("input"), case.get("expected"))`, NEVER truthiness.
3. **`nesting == 0` is valid in Function List Lock**: Flat helper functions without branches have `nesting == 0`, so minimum for `nesting` is `0` while minimums for `cc` and `lines` are `1`.
4. **Fail-closed `code_builder` boundary**: `assemble_builder_prompt` always delegates to `role_access_core.validate_dispatch_boundary("code_builder", ...)` and raises `ValueError` on ANY violation (forbidden artifact key such as `cases`, `catalog`, `decisions`, `spec`, `design`, unknown artifact key, or disallowed path in `file_paths`).
5. **Exact `reconciled_decisions` forwarding**: `evaluate_kp1_prep` passes `[]` ONLY when `reconciled_decisions is None`; any non-`None` invalid value (e.g., `{}` or invalid entry dict) is forwarded directly to `decision_ledger_core.evaluate_blocking_gate` so its `ValueError` surfaces cleanly.
6. **Zero hidden state & zero I/O**: Only `keyword`, `re`, `typing.Any`, and the three direct Layer-1 dependencies are imported; no caller objects are mutated.
7. **One-line contract clarifications**:
   - `_parse_function_spec`: partial `budget` falls back per missing key to `DEFAULT_MAX_*`, non-`dict` `budget` raises `TypeError`, and `constants: None` defaults to `[]`.
   - `validate_acceptance_contract`: returns `""` for invalid `unit` (`KPP-015`) and `raw_unit.strip()` when valid.
   - `_parse_ambiguity_match`: strips both `topic` and `question` after splitting on `"|"`.

## 6. Complexity Budget Verification

- Maximum estimated `CC` across all 24 functions: **6** (`<= 6` ceiling).
- Maximum estimated `nesting`: **2** (`<= 3` ceiling).
- Maximum estimated `non-empty lines`: **22** (`validate_function_list_lock`; `<= 25` ceiling).

## 7. Spec Traceability Matrix

| Spec | Covered By |
| --- | --- |
| SPEC-KPP-01 | `parse_spec_markers`, `_parse_ambiguity_match`, `_SPEC_ID_RE`, `_OPEN_AMBIGUITY_RE` |
| SPEC-KPP-02 | `validate_acceptance_contract`, `_validate_acceptance_case_id_spec`, `_validate_acceptance_case_kind`, `_scan_acceptance_cases`, `VALID_ACCEPTANCE_KINDS` |
| SPEC-KPP-03 | `evaluate_kp1_prep`, `_collect_kp1_blocking_reasons` (integrates `decision_ledger_core.evaluate_blocking_gate`) |
| SPEC-KPP-04 | `validate_function_list_lock`, `_validate_fn_budget_fields`, `_validate_fn_visibility`, `_validate_fn_lock_entry`, `_validate_int_min`, `_is_valid_identifier`, `DEFAULT_MAX_*`, `VALID_VISIBILITIES` |
| SPEC-KPP-05 | `validate_test_depth_contract`, `_has_property_declarations`, `_tally_single_test_case`, `_evaluate_test_cases`, `_validate_str_list` |
| SPEC-KPP-06 | `assemble_builder_prompt`, `_parse_function_spec`, `_check_builder_boundary`, `_format_builder_prompt` (integrates `role_access_core.validate_dispatch_boundary`) |
| SPEC-KPP-07 | All 24 functions (pure stdlib + Layer-1 dependencies, zero I/O, no mutation) |
