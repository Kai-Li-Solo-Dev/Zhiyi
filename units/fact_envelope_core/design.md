# Unit Design: `fact_envelope_core` (rev.2)

- **Unit**: `fact_envelope_core` (Layer 1 — System Core, #1 in DAG)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib only)**: `copy`, `hashlib`, `json`, `re`, `typing.Any`
- **I/O & Side Effects**: Zero file I/O, zero network, zero subprocess, zero randomness, zero timestamps. All functions are pure and deterministic; nested mutable payloads (`evidence`, merged `findings`) are isolated via `copy.deepcopy`.
- **Complexity Ceiling (Hard Gate)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function.

## Module Constants

- `_CONFIDENCE_MAP: dict[str, str] = {"rule": "high", "ai": "medium", "unchecked": "low"}`
- `_VALID_STATUSES: frozenset[str] = frozenset({"open", "confirmed", "rejected", "needs-info"})`
- `_SEMVER_RE: re.Pattern[str] = re.compile(r"\A(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z", re.ASCII)`
  - Strictly enforces SemVer 2.0.0 `MAJOR.MINOR.PATCH` ASCII digits with **no leading zeros** (`"01.0.0"` rejected), **no trailing newline** (`"1.2.3\n"` rejected via `\A...\Z` + `fullmatch`), and **no Unicode digits** (`"１.２.３"` rejected via `re.ASCII`).

## Locked Function List (12 Pure Functions: 6 Core + 6 Shared Helpers)

To guarantee every single function stays well below `CC <= 6`, `nesting <= 3`, and `non-empty lines <= 25` **without omitting any runtime type/shape guard**, validation and extraction logic is factored into 6 minimal helpers alongside the 6 SPEC-facing core functions. Every locked function achieves `CC <= 5`, `nesting <= 2`, and `non-empty lines <= 18`. No additional functions may be added during implementation.

| # | Function Name | Kind | SPEC Mapping | Est. CC | Est. Nesting | Est. Lines |
|---|---|---|---|---:|---:|---:|
| 1 | `require_non_empty_str` | Helper | SPEC-2, SPEC-3, SPEC-4, SPEC-6 | 3 | 1 | 5 |
| 2 | `derive_confidence` | Core | SPEC-1 | 3 | 1 | 6 |
| 3 | `parse_semver` | Helper | SPEC-4, SPEC-5 | 3 | 1 | 7 |
| 4 | `compute_fingerprint` | Core | SPEC-2 | 2 | 1 | 10 |
| 5 | `normalize_finding` | Core | SPEC-3 | 5 | 1 | 18 |
| 6 | `normalize_checked_scope` | Helper | SPEC-4, SPEC-6 | 3 | 1 | 5 |
| 7 | `normalize_unchecked_scope` | Helper | SPEC-4, SPEC-6 | 4 | 2 | 13 |
| 8 | `normalize_envelope` | Core | SPEC-4 | 3 | 1 | 15 |
| 9 | `validate_compat_policy` | Helper | SPEC-5 | 4 | 1 | 7 |
| 10 | `check_schema_compatibility` | Core | SPEC-5 | 4 | 1 | 16 |
| 11 | `extract_envelope_parts` | Helper | SPEC-6 | 5 | 2 | 15 |
| 12 | `merge_envelopes` | Core | SPEC-6 | 5 | 2 | 18 |


---

## Function Specifications

### 1. `require_non_empty_str`
- **Signature**: `def require_non_empty_str(value: Any, field_name: str) -> str:`
- **SPEC-ID**: SPEC-2, SPEC-3, SPEC-4, SPEC-6 (shared validation helper)
- **Inputs**:
  - `value: Any` — candidate value expected to be a non-empty string.
  - `field_name: str` — field label used in error messages.
- **Output**:
  - `str` — `value.strip()` when `value` is a `str` containing at least one non-whitespace character.
- **Boundaries & Exceptions**:
  - Raises `ValueError` if `not isinstance(value, str)` (e.g., `None`, `int`, `list`, `dict`) or `value.strip() == ""`.
- **Estimated Complexity**: `CC = 3`, `nesting = 1`, `non-empty lines = 5`.

---

### 2. `derive_confidence`
- **Signature**: `def derive_confidence(confirmed_by: str) -> str:`
- **SPEC-ID**: SPEC-1
- **Inputs**:
  - `confirmed_by: str` — provenance label (`"rule"`, `"ai"`, or `"unchecked"`).
- **Output**:
  - `str` — `"high"` for `"rule"`, `"medium"` for `"ai"`, `"low"` for `"unchecked"`.
- **Boundaries & Exceptions**:
  - Exact lowercase match only (no implicit `.strip()` or `.lower()`).
  - Checks `isinstance(confirmed_by, str)` before dictionary lookup so unhashable values (e.g., `["rule"]`, `{}`) raise `ValueError` rather than `TypeError`.
  - Raises `ValueError` for empty strings, uppercase/padded variants (`"RULE"`, `" rule "`), unknown labels (`"human"`), or any non-string type.
- **Estimated Complexity**: `CC = 3`, `nesting = 1`, `non-empty lines = 6`.

---

### 3. `parse_semver`
- **Signature**: `def parse_semver(version: str) -> tuple[int, int, int]:`
- **SPEC-ID**: SPEC-4, SPEC-5 (shared strict SemVer 2.0.0 parser)
- **Inputs**:
  - `version: str` — version string in strict SemVer 2.0.0 `MAJOR.MINOR.PATCH` format.
- **Output**:
  - `tuple[int, int, int]` — `(major, minor, patch)` as non-negative Python `int`s.
  - **JSON Test Runner Note**: Because JSON has no native `tuple` type, expected values in `cases.json` are encoded as 3-element JSON arrays (e.g. `[1, 2, 3]`). The test runner MUST assert `isinstance(result, tuple)` first and then compare `list(result) == expect` (or `result == tuple(expect)`).
- **Boundaries & Exceptions**:
  - Uses `_SEMVER_RE.fullmatch(version)` with `\A(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z` and `re.ASCII`.
  - Rejects non-strings, leading zeros (`"01.0.0"`), trailing newlines (`"1.2.3\n"`), Unicode/full-width digits (`"１.２.３"`), `"v"` prefix, negative numbers, pre-release/build suffixes (`"-alpha"`, `"+001"`), and non-3-part versions with `ValueError`.
- **Estimated Complexity**: `CC = 3`, `nesting = 1`, `non-empty lines = 7`.

---

### 4. `compute_fingerprint`
- **Signature**: `def compute_fingerprint(source: str, logical_id: str, content: str) -> str:`
- **SPEC-ID**: SPEC-2
- **Inputs**:
  - `source: str` — non-empty tool/source identifier (trimmed before hashing).
  - `logical_id: str` — non-empty logical rule/item identifier (trimmed before hashing; never a line number).
  - `content: str` — text snippet or payload to normalize and hash (empty string `""` is valid).
- **Output**:
  - `str` — deterministic 16-character lowercase hex string (`sha256` prefix).
- **Canonical Normalization & Hash Contract**:
  1. `clean_source = require_non_empty_str(source, "source")`
  2. `clean_logical_id = require_non_empty_str(logical_id, "logical_id")`
  3. Validate `isinstance(content, str)`; otherwise raise `ValueError`.
  4. `normalized_content = content.replace("\r\n", "\n").replace("\r", "\n").strip()`
  5. `payload = json.dumps([clean_source, clean_logical_id, normalized_content], ensure_ascii=False, separators=(",", ":")).encode("utf-8")`
  6. Return `hashlib.sha256(payload).hexdigest()[:16]`
- **Boundaries & Exceptions**:
  - JSON array serialization eliminates field delimiter collisions (`("ab", "c", "d")` vs `("a", "bc", "d")`).
  - Line numbers are never part of the fingerprint.
  - Raises `ValueError` if `source` or `logical_id` is empty/whitespace/non-string, or if `content` is not a `str`.
- **Estimated Complexity**: `CC = 2`, `nesting = 1`, `non-empty lines = 10`.

---

### 5. `normalize_finding`
- **Signature**: `def normalize_finding(source: str, finding: dict[str, Any]) -> dict[str, Any]:`
- **SPEC-ID**: SPEC-3 (delegates to SPEC-1 via `derive_confidence` and SPEC-2 via `compute_fingerprint`)
- **Inputs**:
  - `source: str` — non-empty envelope source identifier.
  - `finding: dict[str, Any]` — raw finding dict containing:
    - `logical_id: str` (required, non-empty)
    - `summary: str` (required, non-empty)
    - `evidence: dict[str, Any]` (required, must be `dict`)
    - `confirmed_by: str` (required, valid SPEC-1 value)
    - `status: str` (optional, defaults to `"open"` when key is absent; must be a `str` in `_VALID_STATUSES`)
    - `content: str` (optional; retrieved via `finding.get("content", summary)` so an explicit empty string `""` is preserved and **MUST NOT** fall back to `summary`, while non-string values like `None` raise `ValueError` in `compute_fingerprint`)
    - Any caller-supplied `confidence` or extra keys are ignored and omitted from output.
- **Output**:
  - `dict[str, Any]` — canonical finding dict with exact keys:
    ```python
    {
        "id": str,            # compute_fingerprint(source, logical_id, raw_content)
        "logical_id": str,    # trimmed
        "summary": str,       # trimmed
        "evidence": dict,     # copy.deepcopy(evidence) — isolated from caller mutation
        "confirmed_by": str,  # validated
        "confidence": str,    # always derived via derive_confidence(confirmed_by)
        "status": str,        # validated, default "open"
    }
    ```
- **Boundaries & Exceptions**:
  - Always ignores caller-supplied `confidence`.
  - Checks `isinstance(status, str)` before set membership so unhashable `status` values (e.g. `["open"]`, `{}`) raise `ValueError` instead of `TypeError`.
  - Deep-copies `evidence` via `copy.deepcopy(evidence)` so mutating caller dicts after normalization cannot corrupt the canonical finding.
  - Raises `ValueError` for non-dict `finding`, empty/non-string `source`/`logical_id`/`summary`, non-dict `evidence`, invalid `confirmed_by`, invalid/unhashable `status`, or non-string `content`.
- **Estimated Complexity**: `CC = 5`, `nesting = 1`, `non-empty lines = 18`.

---

### 6. `normalize_checked_scope`
- **Signature**: `def normalize_checked_scope(items: list[str]) -> list[str]:`
- **SPEC-ID**: SPEC-4, SPEC-6 (shared checked scope validator, deduplicator, and sorter)
- **Inputs**:
  - `items: list[str]` — list of non-empty scope strings (may be empty `[]`).
- **Output**:
  - `list[str]` — trimmed, deduplicated, ascending-sorted list of strings.
- **Boundaries & Exceptions**:
  - Strictly enforces `isinstance(items, list)` (rejects bare strings like `"src/a.py"`, `None`, tuples, dicts with `ValueError`).
  - Validates every element with `require_non_empty_str`, rejecting empty/whitespace strings and non-string items (e.g. `[123]`) with `ValueError`.
- **Estimated Complexity**: `CC = 3`, `nesting = 1`, `non-empty lines = 5`.

---

### 7. `normalize_unchecked_scope`
- **Signature**: `def normalize_unchecked_scope(entries: list[dict[str, str]]) -> list[dict[str, str]]:`
- **SPEC-ID**: SPEC-4, SPEC-6 (shared unchecked scope validator & deduplicator)
- **Inputs**:
  - `entries: list[dict[str, str]]` — list of unchecked gap dicts `{"item": str, "reason": str}`.
- **Output**:
  - `list[dict[str, str]]` — deduplicated list (keyed by `(trimmed_item, trimmed_reason)` preserving first-seen order) of canonical `{"item": trimmed_item, "reason": trimmed_reason}` dicts.
- **Boundaries & Exceptions**:
  - Empty list `[]` returns `[]`.
  - Raises `ValueError` if `entries` is not a `list`, any element is not a `dict`, or `"item"` / `"reason"` is missing, empty, whitespace-only, or non-string.
- **Estimated Complexity**: `CC = 4`, `nesting = 2`, `non-empty lines = 13`.

---

### 8. `normalize_envelope`
- **Signature**:
  ```python
  def normalize_envelope(
      source: str,
      schema_version: str,
      checked_scope: list[str],
      unchecked_scope: list[dict[str, str]],
      findings: list[dict[str, Any]],
  ) -> dict[str, Any]:
  ```
- **SPEC-ID**: SPEC-4
- **Inputs**:
  - `source: str` — non-empty source identifier.
  - `schema_version: str` — strict SemVer 2.0.0 `MAJOR.MINOR.PATCH` string.
  - `checked_scope: list[str]` — list of non-empty scope strings (validated via `normalize_checked_scope`).
  - `unchecked_scope: list[dict[str, str]]` — list of `{"item": str, "reason": str}` dicts (validated via `normalize_unchecked_scope`).
  - `findings: list[dict[str, Any]]` — list of raw finding dicts (each normalized via `normalize_finding`).
- **Output**:
  - `dict[str, Any]` — canonical `FactEnvelope` dict:
    ```python
    {
        "source": str,                            # trimmed
        "schema_version": str,                    # validated strict SemVer 2.0.0
        "checked_scope": list[str],               # trimmed, unique, sorted ascending
        "unchecked_scope": list[dict[str, str]],  # validated & deduplicated preserving order
        "findings": list[dict[str, Any]],         # each normalized via normalize_finding
    }
    ```
- **Boundaries & Exceptions**:
  - Raises `ValueError` on invalid `source`, malformed `schema_version` (including `"01.0.0"`, `"1.2.3\n"`, `"１.２.３"`), non-list `checked_scope` / `unchecked_scope` / `findings` (e.g. `"src/a.py"`, `None`), invalid items in `checked_scope` (e.g. `[123]`), malformed `unchecked_scope` entries, or invalid findings.
- **Estimated Complexity**: `CC = 3`, `nesting = 1`, `non-empty lines = 15`.

---

### 9. `validate_compat_policy`
- **Signature**: `def validate_compat_policy(min_supported: str, max_major: int) -> tuple[int, int, int]:`
- **SPEC-ID**: SPEC-5 (caller policy fail-closed validation helper)
- **Inputs**:
  - `min_supported: str` — minimum supported strict SemVer 2.0.0 string.
  - `max_major: int` — maximum supported major version, non-negative `int` (strictly `type(max_major) is int and max_major >= 0`, rejecting `True` and `False`).
- **Output**:
  - `tuple[int, int, int]` — parsed `min_tuple = (min_major, min_minor, min_patch)`.
  - **JSON Test Runner Note**: Returns a Python `tuple[int, int, int]`; `cases.json` encodes expected values as a 3-element JSON array. Runner MUST assert `isinstance(result, tuple)` before comparing values.
- **Boundaries & Exceptions**:
  - Raises `ValueError` if `min_supported` is malformed, `max_major` is not a plain `int` (rejects `bool` `True`/`False`, `float`, `str`, `None`), `max_major < 0`, or **`min_major > max_major`** (contradictory policy range).
- **Estimated Complexity**: `CC = 4`, `nesting = 1`, `non-empty lines = 7`.

---

### 10. `check_schema_compatibility`
- **Signature**: `def check_schema_compatibility(reported_version: Any, min_supported: str, max_major: int) -> dict[str, Any]:`
- **SPEC-ID**: SPEC-5
- **Inputs**:
  - `reported_version: Any` — version reported by external tool (may be missing, empty, or malformed).
  - `min_supported: str` — minimum supported strict SemVer 2.0.0 string.
  - `max_major: int` — maximum supported non-negative `int` (rejecting `bool`).
- **Output**:
  - `dict[str, Any]` with keys `{"compatible": bool, "status": str, "reason": str}`:
    - Invalid/missing/malformed `reported_version` (including `None`, `""`, `"1.2.3\n"`, `"01.0.0"`, `"１.２.３"`) -> `{"compatible": False, "status": "invalid_version", "reason": "reported_version must be a valid MAJOR.MINOR.PATCH string"}`
    - `reported_major > max_major` -> `{"compatible": False, "status": "incompatible", "reason": f"major version {reported_major} exceeds max_major {max_major}"}`
    - `reported_tuple < min_tuple` -> `{"compatible": False, "status": "incompatible", "reason": f"version {reported_version} is below min_supported {min_supported}"}`
    - Otherwise -> `{"compatible": True, "status": "compatible", "reason": ""}`
- **Boundaries & Exceptions**:
  - **Evaluation Order (Fail-Closed)**: Calls `validate_compat_policy(min_supported, max_major)` **FIRST**. Any policy error (malformed `min_supported`, negative/bool `max_major`, or `min_major > max_major`) MUST raise `ValueError` even if `reported_version` is also invalid (e.g. `("bad", "bad", 2)` raises `ValueError`).
  - Never raises on malformed `reported_version` once policy is valid; always returns structured `invalid_version` dict.
- **Estimated Complexity**: `CC = 4`, `nesting = 1`, `non-empty lines = 16`.

---

### 11. `extract_envelope_parts`
- **Signature**: `def extract_envelope_parts(envelope: Any) -> tuple[str, list[str], list[dict[str, str]], list[tuple[str, dict[str, Any]]]]:`
- **SPEC-ID**: SPEC-6 (per-envelope validation & deep-copy extraction helper)
- **Inputs**:
  - `envelope: Any` — single candidate `FactEnvelope` dict.
- **Output**:
  - `tuple` of `(clean_source, clean_checked_scope, clean_unchecked_scope, finding_pairs)` where `finding_pairs` is `list[tuple[str, dict[str, Any]]]` of `(finding_id, copy.deepcopy(finding))`.
  - **JSON Test Runner Note**: Returns nested Python `tuple`s; `cases.json` encodes expected tuples as JSON arrays. Runner MUST assert `isinstance(result, tuple)` before converting/comparing with `expect`.
- **Boundaries & Exceptions**:
  - Raises `ValueError` if `envelope` is not a `dict`, `source` is missing/empty/non-string, `checked_scope` is missing/non-list/contains invalid items, `unchecked_scope` is missing/non-list/contains invalid entries, `findings` is missing/non-list, or any finding element is not a `dict` or has a missing/empty/non-string `"id"`.
  - Deep-copies every finding dict via `copy.deepcopy(finding)` so merged outputs are completely isolated from input mutations.
- **Estimated Complexity**: `CC = 5`, `nesting = 2`, `non-empty lines = 15`.

---

### 12. `merge_envelopes`
- **Signature**: `def merge_envelopes(envelopes: list[dict[str, Any]]) -> dict[str, Any]:`
- **SPEC-ID**: SPEC-6
- **Inputs**:
  - `envelopes: list[dict[str, Any]]` — non-empty list of valid `FactEnvelope` dicts.
- **Output**:
  - `dict[str, Any]` — merged summary payload:
    ```python
    {
        "sources": list[str],                     # unique, trimmed, sorted ascending
        "checked_scope": list[str],               # unique, trimmed, sorted ascending
        "unchecked_scope": list[dict[str, str]],  # deduplicated preserving all gaps in order
        "findings": list[dict[str, Any]],         # deep-copied, deduplicated by finding["id"] preserving first-seen order
        "has_unchecked": bool,                    # True iff unchecked_scope is non-empty
    }
    ```
- **Boundaries & Exceptions**:
  - Validates `if not isinstance(envelopes, list) or not envelopes: raise ValueError(...)` first.
  - Delegates per-envelope validation and finding deep-copying to `extract_envelope_parts(env)`.
  - Preserves existing finding `id` values without recomputing them; first-seen finding wins on duplicate `id` (`findings_by_id.setdefault(fid, finding_copy)`).
  - Honest reporting invariant: if any input envelope has at least one `unchecked_scope` entry, `has_unchecked` MUST be `True` and every gap MUST be preserved.
  - Raises `ValueError` on empty list, non-list `envelopes`, non-dict elements, missing required keys, or invalid field types.
- **Estimated Complexity**: `CC = 5`, `nesting = 2`, `non-empty lines = 18`.

---

## Non-Goals & Architectural Boundaries
- No file reads, JSON file I/O, environment reads, or subprocess calls.
- Does not verify verbatim source file citations (`report_verify_core`).
- Does not evaluate `block` / `warn` policy decisions (`policy_preset_core`).
