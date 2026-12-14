# Unit Spec: `fact_envelope_core` (rev.2)

- **Unit**: `fact_envelope_core` (Layer 1 — System Core, #1 in DAG)
- **Language**: Python 3.11+ (stdlib only, zero I/O, zero network, zero subprocess)
- **Dependencies**: None
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Provide the canonical, deterministic `FactEnvelope` contract shared by all Zhiyi vNext gates, Keypoints, and external tool bridges (`zhiyimap`, `zhiyilink`, `zhiyienv`). Enforce honest reporting of `unchecked_scope`, derived confidence (never self-rated by AI), stable content-based fingerprints (never line numbers), and external tool `schema_version` compatibility checks.

## Numbered Requirements

- **SPEC-1 (Derived Confidence)**: Map `confirmed_by` deterministically to confidence: `"rule"` -> `"high"`, `"ai"` -> `"medium"`, `"unchecked"` -> `"low"`. Any other value (empty string, unknown label, wrong/unhashable type) MUST raise `ValueError`.
- **SPEC-2 (Stable Content Fingerprint)**: Compute a deterministic 16-char lowercase hex fingerprint (`sha256` prefix) from `(trimmed_source, trimmed_logical_id, normalized_content)` where `source` and `logical_id` are stripped of leading/trailing whitespace, and `normalized_content` strips leading/trailing whitespace and normalizes `\r\n` / `\r` to `\n`. Line numbers are NEVER part of the fingerprint. Empty/non-string `source` or `logical_id`, or non-string `content`, MUST raise `ValueError`.
- **SPEC-3 (Finding Normalization)**: Build a canonical finding dict with required keys: `id` (fingerprint), `logical_id` (trimmed), `summary` (trimmed), `evidence` (deep-copied dict), `confirmed_by`, `confidence` (always derived via SPEC-1, ignoring any caller-supplied confidence), `status` (`"open" | "confirmed" | "rejected" | "needs-info"`, default `"open"`). Reject empty/non-string `summary`, non-dict `evidence`, non-string `content` (empty string `""` is valid and MUST NOT fall back to `summary`), or invalid/unhashable `status` with `ValueError`.
- **SPEC-4 (Envelope Normalization)**: Build a canonical `FactEnvelope` dict with keys: `source` (trimmed non-empty str), `schema_version` (strict SemVer 2.0.0 `MAJOR.MINOR.PATCH` ASCII non-negative integers with NO leading zeros like `"01.0.0"` and NO trailing newline like `"1.2.3\n"`), `checked_scope` (must be a `list` of non-empty strings -> trimmed, deduplicated, sorted), `unchecked_scope` (must be a `list` of dicts `{"item": str, "reason": str}`, both non-empty trimmed, deduplicated preserving order), `findings` (must be a `list` of normalized findings). Reject invalid types or values with `ValueError`.
- **SPEC-5 (External Tool Schema Version Compatibility)**: Given `(reported_version, min_supported, max_major)`:
  - Validate caller policy FIRST: `min_supported` must be a valid strict SemVer 2.0.0 string, `max_major` must be a non-negative `int` (explicitly rejecting `bool` such as `True`/`False`), and `min_major <= max_major`. Any violation MUST raise `ValueError` even if `reported_version` is also invalid.
  - Then check `reported_version`: if missing/non-string/empty/malformed (including leading zeros or trailing `\n`) -> return `{"compatible": False, "status": "invalid_version", "reason": ...}`.
  - If `reported_major > max_major` or `reported_tuple < min_tuple` -> return `{"compatible": False, "status": "incompatible", "reason": ...}`.
  - Otherwise -> return `{"compatible": True, "status": "compatible", "reason": ""}`.
- **SPEC-6 (Honest Envelope Merge)**: Merge a non-empty `list` of valid `FactEnvelope` dicts into `{"sources": sorted unique trimmed list, "checked_scope": sorted unique trimmed list, "unchecked_scope": deduplicated list preserving all gaps in order, "findings": deep-copied and deduplicated by finding `id` preserving order, "has_unchecked": bool}`. Reject empty list, non-list `envelopes`, non-dict elements, or invalid `source`/`checked_scope`/`unchecked_scope`/`findings` field types with `ValueError`.

## Boundaries & Non-Goals
- No file reads, no JSON file I/O, no subprocess execution, no timestamps/randomness.
- Does NOT perform verbatim file citation verification (that belongs to `report_verify_core`).
- Does NOT decide `block` vs `warn` policy (that belongs to `policy_preset_core`).
