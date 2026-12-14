# Unit Design: `guard_scope_core`

- **Unit**: `guard_scope_core` (Layer 1 — System Core, `#10` in DAG)
- **Language**: Python 3.11+
- **Allowed Imports (stdlib + Layer-1 dependency only, zero I/O)**:
  - `re`, `typing.Any`
  - `from zhiyi.core.fact_envelope_core import normalize_envelope, require_non_empty_str`
- **Complexity Budget (strict)**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function (all locked functions target `CC <= 6`, `nesting <= 2`, `lines <= 22`)
- **Function Count**: 6 public functions + 13 internal helpers = **19 total functions**

## 1. Module Constants (Exact Lock)

| Constant | Value / Definition | Purpose |
| --- | --- | --- |
| `DEFAULT_WARN_THRESHOLD` | `1` | Default strike threshold for `"warn"` (SPEC-GRD-04) |
| `DEFAULT_ESCALATE_THRESHOLD` | `2` | Default strike threshold for `"escalate"` (SPEC-GRD-04) |
| `DEFAULT_HALT_THRESHOLD` | `3` | Default strike threshold for `"halt"` (SPEC-GRD-04) |
| `GUARD_LEVELS` | `("clear", "warn", "escalate", "halt")` | Ordered canonical guard levels (SPEC-GRD-04) |
| `VALID_EVENT_KINDS` | `frozenset({"pass", "failure", "scope_violation", "guard_warning"})` | Allowed event `kind` values (SPEC-GRD-05) |
| `VALID_COUNT_MODES` | `frozenset({"consecutive", "cumulative"})` | Allowed strike counting modes (SPEC-GRD-05) |
| `DEFAULT_ENVELOPE_SOURCE` | `"guard_scope"` | Default `FactEnvelope.source` aligned with `role_access_core` (SPEC-GRD-06) |
| `DEFAULT_SCHEMA_VERSION` | `"1.0.0"` | Default `FactEnvelope.schema_version` (SPEC-GRD-06) |
| `_CONTROL_CHAR_RE` | `re.compile(r"[\x00-\x1f\x7f]")` | Detects ASCII control characters (`\n`, `\r`, `\t`, `\0`, `DEL`) (SPEC-GRD-01) |
| `_FORBIDDEN_PATH_RE` | `re.compile(r"\A(?:/|[A-Za-z]:)|/\Z")` | Detects absolute POSIX paths, Windows drive prefixes, and trailing `/` (SPEC-GRD-01) |
| `_MULTI_SLASH_RE` | `re.compile(r"/+")` | Collapses repeated `/` separators (SPEC-GRD-01) |
| `_PARTIAL_DS_RE` | `re.compile(r"[^/]\*\*|\*\*[^/]")` | Rejects `**` combined with non-`/` characters in a single segment (SPEC-GRD-02) |
| `_SCOPE_FINDING_META` | `{"excluded_hit": ("GUARD-SCOPE-EXCLUDED", "Changed file matches excluded glob"), "out_of_scope": ("GUARD-SCOPE-OUT", "Changed file is outside allowed scope globs")}` | Canonical `logical_id` prefix and summary prefix per scope violation kind (SPEC-GRD-06) |

## 2. Locked Public API (6 Functions)

| # | Function | Signature | Spec | Est. CC / Nesting / Lines | Contract Summary |
| --- | --- | --- | --- | --- | --- |
| 1 | `normalize_rel_path` | `(raw_path: Any) -> str` | SPEC-GRD-01 | `1 / 0 / 3` | Calls `_validate_raw_text(raw_path, "path")` and `_clean_posix_segments(clean, "path")`, returning `"/".join(parts)`. Raises `TypeError` for non-`str` and `ValueError` for invalid paths. |
| 2 | `match_glob` | `(path: Any, pattern: Any) -> bool` | SPEC-GRD-02 | `1 / 0 / 4` | Normalizes `path` via `normalize_rel_path(path)`, compiles `pattern` via `_compile_glob_regex(_normalize_glob_segments(pattern))`, and returns `regex.fullmatch(norm_path) is not None`. |
| 3 | `evaluate_scope_boundary` | `(changed_files: Any, include_globs: Any, exclude_globs: Any = None) -> dict[str, Any]` | SPEC-GRD-03 | `4 / 1 / 19` | Validates `changed_files` is `list` (else `TypeError`), compiles `include_globs` and `exclude_globs` (default `[]`) via `_compile_glob_list`, normalizes/dedups/sorts `changed_files`, partitions via `_partition_scoped_files`, and returns `{"passed", "in_scope", "out_of_scope", "excluded_hits", "checked_files", "violation_count"}`. |
| 4 | `classify_guard_level` | `(strikes: Any, warn_threshold: Any = DEFAULT_WARN_THRESHOLD, escalate_threshold: Any = DEFAULT_ESCALATE_THRESHOLD, halt_threshold: Any = DEFAULT_HALT_THRESHOLD) -> dict[str, Any]` | SPEC-GRD-04 | `5 / 1 / 19` | Validates `strikes >= 0` and `1 <= warn < escalate < halt` via `_validate_int_value` (`TypeError` for non-`int`/bool, `ValueError` for invalid range/order). Uses a compact level-selection expression (`level = "halt" if s >= halt else "escalate" if s >= escalate else "warn" if s >= warn else "clear"`) to stay `<= 22` lines, computes `remaining_before_halt`, `requires_human`, `halted`, and returns the tier dict. |
| 5 | `evaluate_guard_strikes` | `(events: Any, warn_threshold: Any = DEFAULT_WARN_THRESHOLD, escalate_threshold: Any = DEFAULT_ESCALATE_THRESHOLD, halt_threshold: Any = DEFAULT_HALT_THRESHOLD, count_mode: Any = "consecutive") -> dict[str, Any]` | SPEC-GRD-05 | `4 / 1 / 17` | Validates `events` is `list` and `count_mode` is `str` in `VALID_COUNT_MODES`, tallies via `_tally_guard_events(events, count_mode)` (which already includes `"count_mode"` and `"event_count"`), classifies via `classify_guard_level`, and returns `{**tally, "level": tier["level"], "remaining_before_halt": tier["remaining_before_halt"], "requires_human": tier["requires_human"], "halted": tier["halted"], "thresholds": tier["thresholds"]}` (`<= 22` lines). |
| 6 | `build_guard_envelope` | `(scope_result: Any = None, guard_result: Any = None, source: str = DEFAULT_ENVELOPE_SOURCE, schema_version: str = DEFAULT_SCHEMA_VERSION, unchecked_scope: list[dict[str, str]] \| None = None) -> dict[str, Any]` | SPEC-GRD-06 | `5 / 1 / 16` | Calls `_collect_scope_findings` (if `scope_result` is not `None`) BEFORE `_collect_guard_findings` (if `guard_result` is not `None`), locking `findings` append order strictly to: (1) sorted unique `excluded_hits`, (2) sorted unique `out_of_scope`, (3) `guard_result` (`GUARD-TIER-<LEVEL>`). Requires at least one result (else `ValueError`) and delegates final normalization & fingerprinting to `fact_envelope_core.normalize_envelope(source, schema_version, checked_scope, unchecked, findings)`. |

## 3. Locked Internal Helpers (13 Helpers)

| # | Helper | Signature | Est. CC / Nesting / Lines | Responsibility |
| --- | --- | --- | --- | --- |
| 1 | `_validate_raw_text` | `(value: Any, field_name: str) -> str` | `5 / 1 / 8` | Raises `TypeError` if `not isinstance(value, str)`. Raises `ValueError` if `not value or value != value.strip()` or `_CONTROL_CHAR_RE.search(value) is not None`. Returns `value`. |
| 2 | `_clean_posix_segments` | `(raw_text: str, field_name: str) -> list[str]` | `6 / 2 / 12` | Replaces `\` with `/`, collapses `//` via `_MULTI_SLASH_RE`, rejects `_FORBIDDEN_PATH_RE.search(posix) is not None` (`ValueError`). Splits on `/`: raises `ValueError` on `".."`, skips `"."`, collects remaining segments; raises `ValueError` if empty. |
| 3 | `_normalize_glob_segments` | `(raw_pattern: Any) -> list[str]` | `5 / 2 / 10` | Calls `_validate_raw_text` and `_clean_posix_segments`. Rejects `_PARTIAL_DS_RE.search("/".join(parts)) is not None` (`ValueError`). Collapses consecutive `"**"` segments (`if seg != "**" or collapsed[-1:] != ["**"]`). |
| 4 | `_glob_segment_piece` | `(segments: list[str], idx: int, last: int) -> str` | `6 / 1 / 6` | For `seg == "**"`: returns `r"(?:.+/)?"` if `idx == 0`, `r"/.+"` if `idx == last`, else `r"(?:/.*)?"`. For literal/wildcard segments: converts via `re.escape(seg).replace(r"\*", "[^/]*").replace(r"\?", "[^/]")` (safe because `seg` contains no `\` or `/`) and prepends `"/"` unless `idx == 0` or `segments[:idx] == ["**"]`. |
| 5 | `_compile_glob_regex` | `(segments: list[str]) -> re.Pattern[str]` | `3 / 1 / 9` | If `segments == ["**"]`, returns `re.compile(r"\A.+\Z")`. Otherwise builds `r"\A" + "".join(_glob_segment_piece(segments, i, last) for i in range(len(segments))) + r"\Z"` and compiles it. |
| 6 | `_compile_glob_list` | `(globs: Any, field_name: str) -> list[re.Pattern[str]]` | `3 / 1 / 4` | Validates `isinstance(globs, list)` (else `TypeError`) and returns `[_compile_glob_regex(_normalize_glob_segments(p)) for p in globs]`. |
| 7 | `_partition_scoped_files` | `(checked_files: list[str], include_res: list[re.Pattern[str]], exclude_res: list[re.Pattern[str]]) -> tuple[list[str], list[str], list[str]]` | `6 / 2 / 13` | Iterates `checked_files`: matches against `exclude_res` first (`excluded_hits`), then `include_res` (`in_scope`), else `out_of_scope`. Returns `(in_scope, out_of_scope, excluded_hits)`. |
| 8 | `_validate_int_value` | `(value: Any, field_name: str, minimum: int) -> int` | `3 / 1 / 6` | Checks `type(value) is not int` (rejects `bool`, `float`, `str`, `None` with `TypeError`), checks `value < minimum` (`ValueError`), returns `value`. |
| 9 | `_parse_guard_event` | `(event: Any) -> tuple[str, int]` | `6 / 2 / 14` | Validates `isinstance(event, dict)` (`TypeError`), `isinstance(kind, str)` (`TypeError`), `kind in VALID_EVENT_KINDS` (`ValueError`). For `kind == "pass"`: delegates type/sign checking to `weight = _validate_int_value(event.get("weight", 0), "event.weight", 0)` and then checks `if weight != 0: raise ValueError("pass event weight must be 0")` (keeps `CC = 6`). Else delegates to `_validate_int_value(event.get("weight", 1), "event.weight", 1)`. Returns `(kind, weight)`. |
| 10 | `_tally_guard_events` | `(events: list[dict[str, Any]], count_mode: str) -> dict[str, Any]` | `5 / 2 / 21` | Initializes `counts_by_kind` for all 4 canonical kinds to `0`, loops over `events` calling `_parse_guard_event`, resets `current = 0` on `"pass"`, else increments `total` and `current` and updates `peak`. Sets `effective_strikes = current` if `count_mode == "consecutive"` else `total`, and returns `{"count_mode": count_mode, "effective_strikes": effective, "total_strikes": total, "max_consecutive_strikes": peak, "event_count": len(events), "counts_by_kind": counts}`. |
| 11 | `_require_str_list` | `(items: Any, field_name: str) -> list[str]` | `3 / 1 / 4` | Validates `isinstance(items, list)` (else `TypeError`) and returns `[require_non_empty_str(item, field_name) for item in items]`. |
| 12 | `_collect_scope_findings` | `(scope_result: Any, checked_scope: list[str], findings: list[dict[str, Any]]) -> None` | `4 / 2 / 21` | Validates `isinstance(scope_result, dict)` (`TypeError`), extracts `checked_files`, `excluded_hits`, `out_of_scope` via `_require_str_list`, appends `"scope_boundary"` + `checked_files` to `checked_scope`, and appends rule findings in strict order: first every path in `sorted(set(excluded_hits))` (`"excluded_hit"`), then every path in `sorted(set(out_of_scope))` (`"out_of_scope"`) using `_SCOPE_FINDING_META`. |
| 13 | `_collect_guard_findings` | `(guard_result: Any, checked_scope: list[str], findings: list[dict[str, Any]]) -> None` | `5 / 1 / 22` | Validates `isinstance(guard_result, dict)` (`TypeError`), `level` in `GUARD_LEVELS` (`ValueError`), non-negative exact `int` `effective_strikes` and `remaining_before_halt`. Appends `"guard_tier"` to `checked_scope`; if `level != "clear"`, appends `{"logical_id": f"GUARD-TIER-{level.upper()}", "summary": f"Product guard reached level '{level}' with {effective_strikes} strike(s)", "evidence": {"level": level, "effective_strikes": effective_strikes, "remaining_before_halt": remaining_before_halt, "requires_human": bool(guard_result.get("requires_human", level in {"escalate", "halt"})), "halted": bool(guard_result.get("halted", level == "halt"))}, "confirmed_by": "rule", "status": "open"}`. |

## 4. Exact Return Schemas

### `evaluate_scope_boundary`
```json
{
  "passed": true,
  "in_scope": ["zhiyi/core/a.py"],
  "out_of_scope": [],
  "excluded_hits": [],
  "checked_files": ["zhiyi/core/a.py"],
  "violation_count": 0
}
```

### `classify_guard_level`
```json
{
  "strikes": 2,
  "level": "escalate",
  "remaining_before_halt": 1,
  "requires_human": true,
  "halted": false,
  "thresholds": {"warn": 1, "escalate": 2, "halt": 3}
}
```

### `evaluate_guard_strikes`
```json
{
  "count_mode": "consecutive",
  "effective_strikes": 1,
  "total_strikes": 3,
  "max_consecutive_strikes": 2,
  "event_count": 4,
  "counts_by_kind": {
    "pass": 1,
    "failure": 2,
    "scope_violation": 0,
    "guard_warning": 1
  },
  "level": "warn",
  "remaining_before_halt": 2,
  "requires_human": false,
  "halted": false,
  "thresholds": {"warn": 1, "escalate": 2, "halt": 3}
}
```

### `build_guard_envelope`
Exact `fact_envelope_core.normalize_envelope` output schema:
```json
{
  "source": "guard_scope",
  "schema_version": "1.0.0",
  "checked_scope": ["guard_tier", "scope_boundary", "src/a.py"],
  "unchecked_scope": [],
  "findings": [
    {
      "id": "<16-char sha256 hex>",
      "logical_id": "GUARD-SCOPE-OUT:src/a.py",
      "summary": "Changed file is outside allowed scope globs: src/a.py",
      "evidence": {"file": "src/a.py", "violation": "out_of_scope"},
      "confirmed_by": "rule",
      "confidence": "high",
      "status": "open"
    }
  ]
}
```

## 5. Edge-Case & Python Pitfall Guardrails

1. **`bool` is a subclass of `int` in Python**: `_validate_int_value` and `_parse_guard_event` MUST use `type(value) is not int` (never `not isinstance(value, int)`) so `True`/`False` raise `TypeError` instead of silently acting as `1`/`0`.
2. **Exact `re.escape` glob translation safety**: Because `_clean_posix_segments` converts all `\` to `/` and splits on `/`, no segment passed to `_glob_segment_piece` can ever contain `\` or `/`. Therefore `re.escape(seg).replace(r"\*", "[^/]*").replace(r"\?", "[^/]")` is 100% exact and escapes all other regex metacharacters (`.`, `+`, `[`, `]`, `(`, `)`, `^`, `$`, `|`).
3. **Consecutive & partial `**` handling**: `_PARTIAL_DS_RE` rejects `a**`, `**b`, `***` before collapsing consecutive `**` segments, guaranteeing that in `_compile_glob_regex` no two `"**"` segments are ever adjacent.
4. **No `..` substring false positives**: `".."` is rejected ONLY as a whole path segment (`seg == ".."`), so valid filenames like `src/a..b.py` or `src/..hidden` are preserved.
5. **Control-char & whitespace strictness**: `_validate_raw_text` rejects leading/trailing spaces and all ASCII control characters (`0x00–0x1F`, `0x7F`) before any slash normalization, preventing newline-injection bypasses (`"src/a.py\n"`).
6. **Zero hidden state & zero I/O**: No forbidden modules (`os`, `sys`, `pathlib`, `glob`, `io`, `subprocess`, etc.) are imported; all outputs are freshly constructed dicts/lists.

## 6. Complexity Budget Verification

- Maximum estimated `CC` across all 19 functions: **6** (`<= 6` ceiling).
- Maximum estimated `nesting`: **2** (`<= 3` ceiling).
- Maximum estimated `non-empty lines`: **22** (`_collect_guard_findings`; `<= 25` ceiling; `classify_guard_level` `<= 19`, `evaluate_guard_strikes` `<= 17`).

## 7. Spec Traceability Matrix

| Spec | Covered By |
| --- | --- |
| SPEC-GRD-01 | `normalize_rel_path`, `_validate_raw_text`, `_clean_posix_segments`, `_CONTROL_CHAR_RE`, `_FORBIDDEN_PATH_RE`, `_MULTI_SLASH_RE` |
| SPEC-GRD-02 | `match_glob`, `_normalize_glob_segments`, `_glob_segment_piece`, `_compile_glob_regex`, `_PARTIAL_DS_RE` |
| SPEC-GRD-03 | `evaluate_scope_boundary`, `_compile_glob_list`, `_partition_scoped_files` |
| SPEC-GRD-04 | `classify_guard_level`, `_validate_int_value`, `DEFAULT_*_THRESHOLD`, `GUARD_LEVELS` |
| SPEC-GRD-05 | `evaluate_guard_strikes`, `_parse_guard_event`, `_tally_guard_events`, `VALID_EVENT_KINDS`, `VALID_COUNT_MODES` |
| SPEC-GRD-06 | `build_guard_envelope`, `_require_str_list`, `_collect_scope_findings`, `_collect_guard_findings`, `_SCOPE_FINDING_META` |
| SPEC-GRD-07 | All 19 functions (pure stdlib + `fact_envelope_core`, zero I/O, no mutation) |
