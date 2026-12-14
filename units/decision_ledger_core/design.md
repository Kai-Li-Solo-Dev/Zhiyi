# Unit Design: `decision_ledger_core`

- **Unit**: `decision_ledger_core` (Layer 1 — System Core, #2 in DAG)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib only, zero I/O)**: `copy`, `hashlib`, `json`, `re`, `typing.Any`
- **Complexity Budget (strict)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function (all locked functions target `CC <= 5`, `nesting <= 2`, `lines <= 14`)

## 1. Module Constants

| Constant | Value / Definition | Purpose |
| --- | --- | --- |
| `_FINGERPRINT_RE` | `re.compile(r"[0-9a-f]{16}", re.ASCII)` | Exact 16-char lowercase ASCII hex check via `.fullmatch()` |
| `_VALID_STATUSES` | `frozenset({"open", "confirmed", "rejected", "waived"})` | Allowed entry `status` values (SPEC-2) |
| `_SIGNED_STATUSES` | `frozenset({"confirmed", "rejected", "waived"})` | Signed statuses locked against re-litigation (SPEC-4, SPEC-5) |
| `_OPEN_STATUSES` | `frozenset({"open"})` | Filter set for `open_ids` (SPEC-4) |
| `_STALE_STATUSES` | `frozenset({"stale"})` | Filter set for `stale_ids` (SPEC-4) |
| `_VALID_EFFECTIVE_STATUSES` | `frozenset({"open", "confirmed", "rejected", "waived", "stale", "archived"})` | Allowed `effective_status` values (SPEC-3, SPEC-4, SPEC-5) |

## 2. Canonical Fingerprint Serialization Protocol (SPEC-1)

To guarantee deterministic hashing with zero delimiter-collision risk (e.g., `("a|b", "c", "x")` vs `("a", "b|c", "x")`):

1. Validate `scope` and `topic` as non-empty strings after `.strip()`.
2. Validate `text` is a `str` (empty string `""` and whitespace-only strings are allowed and normalize to `""`).
3. Normalize `text`: `normalized_text = text.replace("\r\n", "\n").replace("\r", "\n").strip()`.
4. Serialize canonically as UTF-8 compact JSON array:
   `payload = json.dumps([trimmed_scope, trimmed_topic, normalized_text], ensure_ascii=False, separators=(",", ":")).encode("utf-8")`
5. Return `hashlib.sha256(payload).hexdigest()[:16]`.

## 3. Locked Public API (5 Functions)

| Function | Signature | Spec | Est. CC / Nesting / Lines | Contract Summary |
| --- | --- | --- | --- | --- |
| `compute_subject_fingerprint` | `(scope: Any, topic: Any, text: Any) -> str` | SPEC-1 | `2 / 1 / 9` | Trims `scope`/`topic` (non-empty `str`), normalizes `text` (`\r\n`/`\r` -> `\n`, `.strip()`), returns 16-char lowercase hex SHA-256 prefix. Raises `ValueError` on invalid input. |
| `normalize_decision_entry` | `(entry: Any) -> dict[str, Any]` | SPEC-2 | `2 / 1 / 14` | Validates `entry` is `dict`, projects to the 8 canonical keys (`id`, `scope`, `topic`, `fingerprint`, `status`, `resolution`, `actor`, `round`), strips extra keys, returns `copy.deepcopy(normalized)`. Raises `ValueError` on any invalid or unhashable field. |
| `reconcile_ledger` | `(entries: Any, current_fingerprints: Any) -> list[dict[str, Any]]` | SPEC-3 | `4 / 2 / 13` | Validates `entries` is `list` (no duplicate trimmed `id`s) and `current_fingerprints` is `dict[str, str]` (valid trimmed non-empty keys without trimmed duplicates, valid 16-char hex values). Normalizes each entry, attaches `effective_status`, returns `copy.deepcopy(reconciled)` without mutating inputs. |
| `evaluate_blocking_gate` | `(reconciled_entries: Any) -> dict[str, Any]` | SPEC-4 | `2 / 0 / 10` | Validates `reconciled_entries`, partitions IDs into sorted `open_ids`, `stale_ids`, `signed_ids` (`confirmed`/`rejected`/`waived`), ignores `archived` for blocking/lists, sets `blocked = bool(open_ids or stale_ids)`. |
| `check_relitigation` | `(reconciled_entries: Any, challenged_ids: Any) -> dict[str, Any]` | SPEC-5 | `4 / 2 / 11` | Validates `reconciled_entries` and `challenged_ids` (`list` of non-empty trimmed `str`). Returns `{"relitigated_ids": sorted unique list, "violation": bool}` for challenged IDs whose `effective_status` is in `_SIGNED_STATUSES`. `open`, `stale`, `archived`, and unknown IDs are NOT violations. |

## 4. Locked Internal Helpers (11 Helpers)

All helpers are pure, zero-I/O, and kept strictly below the complexity ceiling:

| Helper | Signature | Est. CC / Nesting / Lines | Responsibility |
| --- | --- | --- | --- |
| `_require_non_empty_str` | `(value: Any, field: str) -> str` | `3 / 1 / 6` | Checks `isinstance(value, str)`, trims via `.strip()`, raises `ValueError` if empty. |
| `_require_fingerprint` | `(value: Any, field: str = "fingerprint") -> str` | `3 / 1 / 3` | Checks `isinstance(value, str)` and `_FINGERPRINT_RE.fullmatch(value)`; rejects uppercase, whitespace, trailing `\n`, wrong length, non-hex. |
| `_require_status` | `(value: Any) -> str` | `3 / 1 / 3` | Checks `isinstance(value, str)` BEFORE `value not in _VALID_STATUSES` (exact match, no whitespace padding). |
| `_require_effective_status` | `(value: Any) -> str` | `3 / 1 / 3` | Checks `isinstance(value, str)` BEFORE `value not in _VALID_EFFECTIVE_STATUSES` (exact match). |
| `_require_round` | `(value: Any) -> int` | `4 / 1 / 3` | Rejects `bool` explicitly (`isinstance(value, bool)`), requires `isinstance(value, int)` and `value >= 1`. |
| `_normalize_resolution` | `(entry: dict[str, Any], status: str) -> str` | `5 / 1 / 8` | Defaults missing key to `""` only when `status == "open"` (explicit `None`/non-`str` still raises `ValueError`). Trims string; requires non-empty when `status != "open"`. |
| `_normalize_actor` | `(entry: dict[str, Any], status: str) -> str` | `5 / 2 / 9` | When `status != "open"`: requires trimmed `str` equal to `"human"`. When `status == "open"`: defaults missing key to `"system"`, validates `isinstance(raw, str)`, returns `raw.strip() or "system"`. |
| `_validate_current_fingerprints` | `(current_fingerprints: Any) -> dict[str, str]` | `4 / 2 / 9` | Validates `dict`, trims each key via `_require_non_empty_str`, rejects duplicate trimmed keys, validates each value via `_require_fingerprint`. |
| `_resolve_effective_status` | `(entry: dict[str, Any], current_fps: dict[str, str]) -> str` | `4 / 1 / 6` | Implements SPEC-3 state table: missing key -> `"archived"`; else if `status != "open"` and fingerprint differs -> `"stale"`; else -> `entry["status"]`. |
| `_extract_reconciled_map` | `(reconciled_entries: Any) -> dict[str, str]` | `5 / 2 / 11` | Shared validator for SPEC-4 and SPEC-5: validates `list` of `dict`s, trims/validates unique `id`s, validates `effective_status`, returns `{id: effective_status}`. |
| `_filter_ids_by_status` | `(status_by_id: dict[str, str], allowed: frozenset[str]) -> list[str]` | `3 / 1 / 2` | Returns sorted list of IDs whose status is in `allowed` (keeps `evaluate_blocking_gate` at `CC = 2`). |

## 5. Edge-Case & Python Pitfall Guardrails

1. **`bool` is a subclass of `int`**: `_require_round` MUST check `isinstance(value, bool)` first so `True` (`== 1`) and `False` (`== 0`) both raise `ValueError`.
2. **Unhashable values**: Every membership test (`in _VALID_STATUSES`, `in _VALID_EFFECTIVE_STATUSES`) and every dict/set key insertion MUST be preceded by `isinstance(value, str)` so `list`/`dict`/`set` inputs raise `ValueError` rather than `TypeError: unhashable type`.
3. **Regex trailing newline trap**: `_FINGERPRINT_RE` MUST use `re.compile(r"[0-9a-f]{16}", re.ASCII)` with `.fullmatch(value)` (never `re.match(r"^[0-9a-f]{16}$", ...)` which accepts `"0123456789abcdef\n"`).
4. **No mutable state leakage**: Both `normalize_decision_entry` and `reconcile_ledger` return `copy.deepcopy(...)` objects and never mutate input lists or dicts.
5. **Open entry with changed fingerprint**: Per SPEC-3, if `id` is present in `current_fingerprints` and `status == "open"`, `effective_status` remains `"open"` even when `entry["fingerprint"] != current_fingerprints[id]`. If `id` is absent from `current_fingerprints`, `effective_status` is `"archived"` regardless of `status`.
6. **Whitespace-trimmed duplicate IDs**: Duplicate detection in `reconcile_ledger` (both `entries` and `current_fingerprints`) and `_extract_reconciled_map` runs AFTER `.strip()`, so `"dec-1"` and `" dec-1 "` are rejected as duplicates.
7. **Duplicate challenged IDs**: `check_relitigation` deduplicates `challenged_ids` after `.strip()` and returns a sorted unique list.

## 6. Spec Traceability Matrix

| Spec | Covered By |
| --- | --- |
| SPEC-1 | `compute_subject_fingerprint`, `_require_non_empty_str` |
| SPEC-2 | `normalize_decision_entry`, `_require_non_empty_str`, `_require_fingerprint`, `_require_status`, `_normalize_resolution`, `_normalize_actor`, `_require_round` |
| SPEC-3 | `reconcile_ledger`, `normalize_decision_entry`, `_validate_current_fingerprints`, `_resolve_effective_status` |
| SPEC-4 | `evaluate_blocking_gate`, `_extract_reconciled_map`, `_require_effective_status`, `_filter_ids_by_status` |
| SPEC-5 | `check_relitigation`, `_extract_reconciled_map`, `_require_effective_status`, `_require_non_empty_str` |
