# Unit Spec: `decision_ledger_core`

- **Unit**: `decision_ledger_core` (Layer 1 — System Core, #2 in DAG)
- **Language**: Python 3.11+ (stdlib only, zero I/O, zero network, zero subprocess)
- **Dependencies**: None
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Provide the deterministic, fingerprint-validated Human Decision Ledger shared by KP1 ambiguity resolution (`#20`), PR review rounds (`#102`), `role_access_core`, and `report_verify_core`. Once a human signs a decision, its content fingerprint locks it so unchanged decisions are never re-litigated, while any edit to the underlying text automatically marks the decision `"stale"` for re-review.

## Numbered Requirements

- **SPEC-1 (Subject Fingerprint)**: Compute a deterministic 16-char lowercase hex SHA-256 prefix from `(trimmed_scope, trimmed_topic, normalized_text)` where `scope` and `topic` are trimmed non-empty strings, and `normalized_text` is a string with leading/trailing whitespace stripped and `\r\n` / `\r` normalized to `\n`. Empty/non-string `scope` or `topic`, or non-string `text`, MUST raise `ValueError`.
- **SPEC-2 (Entry Normalization)**: Normalize a decision entry dict into canonical keys: `id` (trimmed non-empty str), `scope` (trimmed non-empty str), `topic` (trimmed non-empty str), `fingerprint` (exact 16-char lowercase hex `[0-9a-f]{16}`), `status` (`"open" | "confirmed" | "rejected" | "waived"`), `resolution` (trimmed str: MUST be non-empty when `status != "open"`, allowed `""` when `status == "open"`), `actor` (trimmed str: MUST be `"human"` when `status != "open"`, defaults to `"system"` when `status == "open"`), `round` (strict `int`, rejecting `bool`, `>= 1`). Return a fresh deep-copied dict. Any invalid or unhashable type MUST raise `ValueError`.
- **SPEC-3 (Ledger Reconciliation)**: Given `(entries, current_fingerprints)` where `entries` is a `list` of valid decision dicts (no duplicate `id`s) and `current_fingerprints` is a `dict[str, str]` mapping `decision_id -> 16-char hex fingerprint`:
  - Return a new list of deep-copied entries (never mutating inputs) with `effective_status`:
    - If `id` not in `current_fingerprints` -> `"archived"`.
    - Else if `status != "open"` and `entry["fingerprint"] != current_fingerprints[id]` -> `"stale"`.
    - Else -> `entry["status"]`.
  - Non-list `entries`, duplicate entry IDs, non-dict `current_fingerprints`, or malformed fingerprint values MUST raise `ValueError`.
- **SPEC-4 (Blocking Gate Check)**: Given reconciled entries (`list[dict]`), return `{"blocked": bool, "open_ids": sorted list, "stale_ids": sorted list, "signed_ids": sorted list}` where `signed_ids` includes effective statuses `"confirmed"`, `"rejected"`, `"waived"`, and `blocked` is `bool(open_ids or stale_ids)`. Invalid input raises `ValueError`.
- **SPEC-5 (Re-litigation Guard)**: Given `(reconciled_entries, challenged_ids)` where `challenged_ids` is a `list[str]` of decision IDs challenged by an Auditor, return `{"relitigated_ids": sorted unique list, "violation": bool}` containing every challenged ID whose `effective_status` is in `{"confirmed", "rejected", "waived"}` (i.e. signed and fingerprint unchanged). Challenged IDs that are `"open"`, `"stale"`, `"archived"`, or unknown are NOT violations. Invalid types raise `ValueError`.

## Boundaries & Non-Goals
- Pure stdlib only (`copy`, `hashlib`, `json`, `re`, `typing.Any`), zero file/network/subprocess I/O.
- Does NOT read `decisions.json` from disk or render Markdown.
