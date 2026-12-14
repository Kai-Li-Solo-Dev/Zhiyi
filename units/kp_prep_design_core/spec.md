# Unit Spec: `kp_prep_design_core`

- **Unit**: `kp_prep_design_core` (Layer 1 — System Core, `#12` in DAG)
- **Language**: Python 3.11+ (stdlib only, zero file/network/subprocess/env I/O)
- **Direct Dependencies**:
  - `zhiyi/core/fact_envelope_core.py` (`require_non_empty_str`)
  - `zhiyi/core/decision_ledger_core.py` (`evaluate_blocking_gate`)
  - `zhiyi/core/role_access_core.py` (`validate_dispatch_boundary`)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal

Provide pure, deterministic, zero-I/O primitives for KP1 preparation gating, KP2a design & test-depth validation, and `code_builder` prompt assembly:
1. **KP1 Structured Marker Parsing & `acceptance.json` Contract (`#20`)**: deterministically extract `SPEC-<PREFIX>-<NN>` IDs and `[OPEN_AMBIGUITY]` markers from `spec.md` text using regex/line parsing only (zero natural-language heuristics), validate `acceptance.json` (`executable` vs. `paper` cases), and evaluate KP1 readiness alongside `decision_ledger_core.evaluate_blocking_gate`.
2. **KP2a Function List Lock ("法") & Test Depth Contract (`#21`)**: validate declared function lock entries (unique valid Python identifiers, visibility, and complexity budget ceilings `cc <= 6`, `nesting <= 3`, `lines <= 25`) and verify that `cases.json` covers every locked public function with at least one normal case, at least one invalid-input (`raises`) case, and optional property-test declarations.
3. **Deterministic `prompt_<fn>.txt` Assembly via `role_access_core`**: assemble a clean, self-contained builder prompt containing only the target function specification and upstream signatures, fail-closed gated by `role_access_core.validate_dispatch_boundary("code_builder", ...)`.

## Numbered Requirements

- **SPEC-KPP-01 (Structured `spec.md` Marker Parsing — Zero NL Heuristics)**:
  - `parse_spec_markers(spec_text)` MUST reject non-`str` inputs with `TypeError` and empty/whitespace-only strings with `ValueError`.
  - MUST normalize line endings (`\r\n` and `\r` to `\n`) and scan line-by-line (1-indexed) using strict ASCII regexes only — zero natural-language inference.
  - MUST extract all `SPEC-<PREFIX>-<NN>` requirement IDs matching `\bSPEC-[A-Z][A-Z0-9]*-[0-9]{2,}\b` into a deduplicated, lexicographically sorted `spec_ids: list[str]`.
  - MUST extract all `[OPEN_AMBIGUITY]` and `[OPEN_AMBIGUITY: ...]` markers matching `\[OPEN_AMBIGUITY(?::([^\]]*))?\]` in source order into `ambiguities: list[dict[str, Any]]`, where each entry is `{"line": int, "topic": str, "question": str, "raw": str}`:
    - If the body after `:` contains `"|"`, split once on `"|"`: `topic` is the trimmed left side (defaulting to `f"line-{line}"` if empty) and `question` is the trimmed right side.
    - Otherwise, if the trimmed body is non-empty, `topic` is the trimmed body and `question` is `""`.
    - Otherwise (bare `[OPEN_AMBIGUITY]` or empty body), `topic` is `f"line-{line}"` and `question` is `""`.
  - Returns `{"spec_ids": list[str], "ambiguities": list[dict[str, Any]], "has_spec_ids": bool, "has_open_ambiguities": bool}`.

- **SPEC-KPP-02 (`acceptance.json` Schema & `executable`/`paper` Contract — `#20`)**:
  - `validate_acceptance_contract(acceptance, valid_spec_ids=None)` MUST reject non-`dict` `acceptance` with `TypeError`, non-`list` (when not `None`) `valid_spec_ids` with `TypeError`, and empty/non-`str` items in `valid_spec_ids` with `ValueError`.
  - Validates `acceptance` fields without mutating the input and collects deterministic `errors: list[str]`:
    - `unit`: MUST be a non-empty string (returns `raw_unit.strip()` when valid; else appends `"missing_or_invalid_unit"` and returns `""`).
    - `cases`: MUST be a non-empty `list` (else `"cases_must_be_list"` or `"cases_must_not_be_empty"`).
    - Each `case` at index `idx` MUST be a `dict` (else `f"case[{idx}]:not_a_dict"`) with:
      - `id`: non-empty string (else `f"case[{idx}]:invalid_id"`), unique after trimming (else `f"case[{idx}]:duplicate_id:<id>"`).
      - `spec_id`: non-empty string (else `f"case[{idx}]:invalid_spec_id"`); when `valid_spec_ids` is provided, trimmed `spec_id` MUST belong to `valid_spec_ids` (else `f"case[{idx}]:unknown_spec_id:<spec_id>"`).
      - `description`: non-empty string (else `f"case[{idx}]:invalid_description"`).
      - `kind`: string in `{"executable", "paper"}` (else `f"case[{idx}]:invalid_kind"`).
      - For `kind == "executable"`, MUST provide either a non-empty string `command` OR both non-`None` `input` and non-`None` `expected` (else `f"case[{idx}]:executable_missing_runner_spec"`).
  - `paper` cases are permitted for KP1 walkthrough only and NEVER qualify as PR executable proof:
    - `has_executable_coverage = (executable_count > 0)`
    - `paper_only = (executable_count == 0 and paper_count > 0)`
    - `pr_eligible = (not errors) and has_executable_coverage`
  - Returns `{"valid": bool, "unit": str, "total_cases": int, "executable_count": int, "paper_count": int, "has_executable_coverage": bool, "paper_only": bool, "pr_eligible": bool, "errors": list[str]}`.

- **SPEC-KPP-03 (KP1 Readiness Evaluation with `decision_ledger_core`)**:
  - `evaluate_kp1_prep(spec_text, acceptance, reconciled_decisions=None)` combines `parse_spec_markers(spec_text)`, `validate_acceptance_contract(acceptance, valid_spec_ids=spec_info["spec_ids"] if spec_info["has_spec_ids"] else None)`, and `decision_ledger_core.evaluate_blocking_gate([] if reconciled_decisions is None else reconciled_decisions)`.
  - Produces an ordered `blocking_reasons: list[str]` containing any applicable reasons from:
    1. `"missing_spec_ids"` (when `not spec_info["has_spec_ids"]`)
    2. `"open_ambiguities"` (when `spec_info["has_open_ambiguities"]`)
    3. `"invalid_acceptance"` (when `not acc_info["valid"]`)
    4. `"open_decisions"` (when `decision_gate["open_ids"]` is non-empty)
    5. `"stale_decisions"` (when `decision_gate["stale_ids"]` is non-empty)
  - Produces `warnings: list[str]` containing `"paper_only_acceptance"` when `acc_info["paper_only"]` is `True` (a `paper`-only acceptance file does NOT block KP1 walkthrough).
  - Sets `ready = (not blocking_reasons)` and returns `{"ready": bool, "blocking_reasons": list[str], "warnings": list[str], "spec_ids": list[str], "open_ambiguities": list[dict[str, Any]], "acceptance": dict[str, Any], "decision_gate": dict[str, Any]}`.

- **SPEC-KPP-04 (KP2a Function List Lock "法" Validation)**:
  - `validate_function_list_lock(function_lock, max_cc=6, max_nesting=3, max_lines=25)` MUST reject non-`list` `function_lock` with `TypeError`, and MUST validate `max_cc`, `max_nesting`, `max_lines` as exact `int`s (rejecting `bool` and non-`int` with `TypeError`) `>= 1` (else `ValueError`).
  - Collects deterministic `errors: list[str]`:
    - Empty `function_lock` -> `"empty_function_lock"`.
    - Each entry at index `idx` MUST be a `dict` (else `f"fn[{idx}]:not_a_dict"`).
    - `name`: MUST be a valid non-keyword Python ASCII identifier matching `\A[A-Za-z_][A-Za-z0-9_]*\Z` (else `f"fn[{idx}]:invalid_name"`), with no duplicates (else `f"fn[{idx}]:duplicate_name:<name>"`).
    - `visibility`: optional; defaults to `"helper"` if `name` starts with `"_"` else `"public"`. When present, MUST be a string in `{"public", "helper"}` (else `f"fn[{idx}]:invalid_visibility"`).
    - Complexity budget fields (`cc`, `nesting`, `lines`): each MUST be an exact `int` (not `bool`), with minimums `cc >= 1`, `nesting >= 0`, `lines >= 1` (else `f"fn[{idx}]:invalid_<field>"`), and MUST not exceed `max_cc`, `max_nesting`, `max_lines` respectively (else `f"fn[{idx}]:<field>_exceeds_budget:<val>><limit>"`).
    - When `function_lock` is non-empty and no valid `"public"` functions exist -> `"no_public_functions"`.
  - Returns `{"valid": bool, "total_functions": int, "public_functions": list[str], "helper_functions": list[str], "budget": {"max_cc": int, "max_nesting": int, "max_lines": int}, "errors": list[str]}`.

- **SPEC-KPP-05 (KP2a Test Depth & Property-Test Contract — `#21`)**:
  - `validate_test_depth_contract(public_functions, cases_doc, require_properties=False)` validates:
    - `public_functions` is a non-empty `list` (`TypeError` if not `list`, `ValueError` if empty) of unique non-empty strings (`ValueError` on empty/non-`str` or duplicates).
    - `cases_doc` is a `dict` (`TypeError` otherwise).
    - `require_properties` is a `bool` (`TypeError` otherwise).
  - Inspects `cases_doc.get("cases")`:
    - MUST be a `list` (else `"cases_must_be_list"`).
    - Each case at index `idx` MUST be a `dict` (else `f"case[{idx}]:not_a_dict"`) with non-empty string `function` (else `f"case[{idx}]:invalid_function"`) and `raises` either `None` or non-empty string (else `f"case[{idx}]:invalid_raises"`).
    - For each valid case targeting a locked public function, increments `normal` count when `raises is None` or `invalid` count when `raises` is a non-empty string.
  - Enforces `#21` coverage for every locked public function (in sorted order):
    - Requires `normal >= 1` (else adds function to `missing_normal` and appends `f"missing_normal_case:<fn>"`).
    - Requires `invalid >= 1` (else adds function to `missing_invalid` and appends `f"missing_invalid_case:<fn>"`).
  - Property-test declaration check:
    - `has_properties` is `True` iff `cases_doc.get("property_cases") is True` OR `cases_doc.get("properties")` is a non-empty `list` where every item is either a non-empty string or a `dict` with a non-empty string `"id"`.
    - When `require_properties is True` and `not has_properties`, appends `"missing_property_tests"`.
  - Returns `{"valid": bool, "coverage": dict[str, dict[str, int]], "missing_normal": list[str], "missing_invalid": list[str], "has_properties": bool, "errors": list[str]}`.

- **SPEC-KPP-06 (Deterministic `prompt_<fn>.txt` Assembly with `role_access_core` Boundary Check)**:
  - `assemble_builder_prompt(function_name, function_spec, upstream_signatures=None, extra_artifacts=None, file_paths=None)` validates:
    - `function_name`: `str` (`TypeError` otherwise) and valid non-keyword Python ASCII identifier (`ValueError` otherwise).
    - `function_spec`: `dict` (`TypeError` otherwise) containing non-empty string `signature`, non-empty `list[str]` `rules`, optional `list[str]` `constants` (`None` or omitted defaults to `[]`), and optional `dict` `budget` (non-`dict` when not `None` raises `TypeError`; partial `budget` falls back per missing key to `DEFAULT_MAX_CC=6`, `DEFAULT_MAX_NESTING=3`, `DEFAULT_MAX_LINES=25`; each provided value must be a positive exact `int`).
    - `upstream_signatures`: `None` or `list[str]` of non-empty strings (`TypeError` if not `list`/`None`, `ValueError` on invalid item).
    - `extra_artifacts`: `None` or `dict` (`TypeError` otherwise); `file_paths`: `None` or `list` (`TypeError` otherwise).
  - Constructs `filename = f"prompt_{function_name}.txt"` and calls `role_access_core.validate_dispatch_boundary("code_builder", artifact_map, file_paths=[filename, *paths])` where `artifact_map` contains any keys from `extra_artifacts` plus `"prompt_fn": filename` and `"upstream_signatures": upstream`.
  - **Fail-Closed**: if `not boundary["allowed"]` (e.g., any forbidden artifact such as `cases`, `catalog`, `decisions`, `spec`, `design` or any disallowed file path), MUST raise `ValueError` listing the boundary violations and NEVER return prompt text.
  - Deterministically formats `prompt_text` using this exact line-by-line template joined by single `"\n"` (no blank lines, no trailing newline, preserved input order):
    1. `# Target Function: {fn_name}` (inline)
    2. `## Signature`
    3. `{signature}` (unbulleted)
    4. `## Complexity Budget`
    5. `CC <= {max_cc}, nesting <= {max_nesting}, non-empty lines <= {max_lines}` (unbulleted)
    6. `## Rules`
    7. `"- {rule}"` for each item in `rules`
    8. `## Constants`
    9. `"- {const}"` for each item in `constants`, or `"- (none)"` if empty
    10. `## Upstream Signatures`
    11. `"- {sig}"` for each item in `upstream_signatures`, or `"- (none)"` if empty
  - Returns `{"filename": str, "prompt_text": str, "boundary": dict[str, Any]}`.

- **SPEC-KPP-07 (Determinism, Immutability, & Zero I/O)**:
  - Pure Python stdlib (`keyword`, `re`, `typing.Any`) plus direct Layer-1 dependencies (`fact_envelope_core`, `decision_ledger_core`, `role_access_core`) only.
  - Zero filesystem, network, subprocess, environment, or wall-clock I/O; no mutation of caller-supplied objects; no mutable module-level state.

## Boundaries & Non-Goals

- Does NOT read `spec.md`, `design.md`, `acceptance.json`, `cases.json`, or `decisions.json` from disk, nor write `prompt_<fn>.txt` to disk (Layer-2 runner handles all file I/O).
- Does NOT run pytest, Hypothesis, or shell commands for `acceptance.json` `executable` cases (handled by `#13 kp_exam_attrib_core` and `zhiyi/sandbox/runner.py`).
- Does NOT perform semantic or natural-language ambiguity detection (Maintainer AI Skill marks `[OPEN_AMBIGUITY]` explicitly).
