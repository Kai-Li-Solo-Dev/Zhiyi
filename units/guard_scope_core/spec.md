# Unit Spec: `guard_scope_core`

- **Unit**: `guard_scope_core` (Layer 1 — System Core, `#10` in DAG)
- **Language**: Python 3.11+ (stdlib only, zero file/network/subprocess/env I/O)
- **Direct Dependencies**:
  - `zhiyi/core/fact_envelope_core.py` (`normalize_envelope`, `require_non_empty_str`)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal

Provide pure, deterministic, zero-I/O primitives for:
1. **Scope Glob Boundary Checking**: normalizing relative POSIX file paths, matching paths against `*` / `?` / `**` glob patterns without touching the filesystem, and partitioning changed files into `in_scope`, `out_of_scope`, and `excluded_hits` with fail-closed exclude-overrides-include precedence.
2. **Product Guard Strike & Tier Counting**: evaluating strike counts across a sequence of unit/pipeline events against configurable `warn` / `escalate` / `halt` thresholds to determine the guard level, remaining budget before halt, and human-intervention requirement with zero hidden state or wall-clock I/O.
3. **FactEnvelope Emission**: packaging scope boundary and guard tier results into canonical `FactEnvelope` dicts via `fact_envelope_core.normalize_envelope`.

## Numbered Requirements

- **SPEC-GRD-01 (Relative POSIX Path Normalization — Fail-Closed)**:
  - `normalize_rel_path(raw_path)` MUST reject non-`str` inputs with `TypeError`.
  - MUST reject empty strings, strings with leading/trailing whitespace, and strings containing any ASCII control character (`ord(ch) < 32` or `ord(ch) == 127`, including `\n`, `\r`, `\t`, `\0`) with `ValueError`.
  - MUST convert `\` to `/` and collapse consecutive `/` into a single `/`.
  - MUST reject absolute paths (leading `/`, UNC `//...`, or Windows drive prefixes `[A-Za-z]:`) and trailing `/` directory paths with `ValueError`.
  - MUST reject any path segment equal to `".."` (path traversal) with `ValueError`, while permitting `".."` inside a filename segment (e.g., `a..b.py`, `..hidden`).
  - MUST strip leading `./` and embedded `.` segments; if the resulting path has no segments (e.g., `"."`, `"./"`, `"./."`), MUST raise `ValueError`.
  - Returns the canonical relative POSIX path joined by `"/"`.

- **SPEC-GRD-02 (Pure Glob Pattern Validation & Matching)**:
  - `match_glob(path, pattern)` validates and normalizes `path` per `SPEC-GRD-01`, and validates `pattern` with the same type, whitespace, control-char, absolute/trailing-slash, and `..` rules (`TypeError` for non-`str`, `ValueError` for invalid pattern).
  - Matching is **case-sensitive** and purely lexical (no filesystem access, no `pathlib.Path.glob`, no `glob` module).
  - Supported wildcards:
    - `*` matches zero or more non-`/` characters within a single path segment.
    - `?` matches exactly one non-`/` character within a single path segment.
    - `**` MUST occupy an entire path segment; any segment containing `**` alongside other characters (e.g., `foo**`, `***`, `a**b`) MUST raise `ValueError`. Consecutive `**` segments (`**/**`) are collapsed into a single `**`.
    - Exact `**` semantics:
      - Standalone `**` matches any valid normalized relative file path.
      - Leading `**/` matches zero or more leading directories (e.g., `**/*.py` matches both `a.py` and `x/y/a.py`).
      - Middle `/**/` matches zero or more intermediate directories (e.g., `src/**/*.py` matches `src/a.py`, `src/x/a.py`, and `src/x/y/a.py`).
      - Trailing `/**` matches one or more segments beneath the prefix (e.g., `src/**` matches `src/a.py` and `src/x/y.py`, and does NOT match a file literally named `src`).
    - All regex metacharacters other than `*` and `?` (e.g., `.`, `+`, `(`, `)`, `[`, `]`, `^`, `$`) MUST be treated as literal characters.

- **SPEC-GRD-03 (Scope Boundary Evaluation & Exclude Precedence)**:
  - `evaluate_scope_boundary(changed_files, include_globs, exclude_globs=None)` validates that `changed_files` and `include_globs` are `list`s and `exclude_globs` is `None` or `list` (else `TypeError`), and validates every path and glob pattern per `SPEC-GRD-01` and `SPEC-GRD-02`.
  - Normalizes, deduplicates, and lexicographically sorts `changed_files` into `checked_files`.
  - **Fail-Closed Precedence**: for each file in `checked_files`:
    1. If it matches any pattern in `exclude_globs`, it is classified ONLY into `excluded_hits` (exclude overrides include).
    2. Else if it matches any pattern in `include_globs`, it is classified into `in_scope`.
    3. Else it is classified into `out_of_scope` (including when `include_globs` is empty).
  - Returns `{"passed": bool, "in_scope": list[str], "out_of_scope": list[str], "excluded_hits": list[str], "checked_files": list[str], "violation_count": int}` where `violation_count == len(out_of_scope) + len(excluded_hits)` and `passed == (violation_count == 0)`.

- **SPEC-GRD-04 (Guard Threshold Validation & Tier Classification)**:
  - `classify_guard_level(strikes, warn_threshold=1, escalate_threshold=2, halt_threshold=3)` validates that `strikes` and all three thresholds are exact `int`s (rejecting `bool` and non-`int` with `TypeError`).
  - `strikes` MUST be `>= 0`; thresholds MUST satisfy `1 <= warn_threshold < escalate_threshold < halt_threshold` (else `ValueError`).
  - Deterministic tier mapping:
    - `strikes >= halt_threshold` -> `"halt"`
    - `strikes >= escalate_threshold` -> `"escalate"`
    - `strikes >= warn_threshold` -> `"warn"`
    - `strikes < warn_threshold` -> `"clear"`
  - Computes `remaining_before_halt = max(0, halt_threshold - strikes)`, `requires_human = level in {"escalate", "halt"}`, and `halted = (level == "halt")`.
  - Returns `{"strikes": int, "level": str, "remaining_before_halt": int, "requires_human": bool, "halted": bool, "thresholds": {"warn": int, "escalate": int, "halt": int}}`.

- **SPEC-GRD-05 (Deterministic Event-Sequence Strike Counting)**:
  - `evaluate_guard_strikes(events, warn_threshold=1, escalate_threshold=2, halt_threshold=3, count_mode="consecutive")` validates `events` is a `list` of `dict`s (`TypeError` otherwise) and `count_mode` is a `str` (`TypeError` otherwise) in `{"consecutive", "cumulative"}` (`ValueError` otherwise).
  - Each event `dict` MUST have `"kind"` (`str` -> else `TypeError`) in `{"pass", "failure", "scope_violation", "guard_warning"}` (`ValueError` otherwise).
  - Optional `"weight"` MUST be an exact `int` (not `bool`; else `TypeError`):
    - For `"pass"`: defaults to `0`; any non-zero value MUST raise `ValueError`.
    - For strike kinds (`"failure"`, `"scope_violation"`, `"guard_warning"`): defaults to `1`; any value `< 1` MUST raise `ValueError`.
  - Extra metadata keys in event dicts (e.g., `unit_id`, `reason`) are ignored without error.
  - Tracks `total_strikes` (sum of all strike weights), `max_consecutive_strikes` (peak consecutive strike weight between `"pass"` events), `counts_by_kind` (event count per canonical kind), and `effective_strikes` (trailing consecutive strike weight after the last `"pass"` when `count_mode == "consecutive"`, or `total_strikes` when `count_mode == "cumulative"`).
  - Classifies `effective_strikes` via `SPEC-GRD-04` and returns the combined summary dict with `count_mode`, `effective_strikes`, `total_strikes`, `max_consecutive_strikes`, `event_count`, `counts_by_kind`, `level`, `remaining_before_halt`, `requires_human`, `halted`, and `thresholds`.

- **SPEC-GRD-06 (Canonical FactEnvelope Emission)**:
  - `build_guard_envelope(scope_result=None, guard_result=None, source="guard_scope", schema_version="1.0.0", unchecked_scope=None)` requires at least one of `scope_result` or `guard_result` to be non-`None` (else `ValueError`).
  - Validates `scope_result` (if provided) as a `dict` with `list[str]` fields `checked_files`, `excluded_hits`, `out_of_scope`, adding `"scope_boundary"` and all `checked_files` to `checked_scope`, and emitting `confirmed_by="rule"`, `status="open"` findings:
    - `logical_id="GUARD-SCOPE-EXCLUDED:<path>"`, `evidence={"file": <path>, "violation": "excluded_hit"}` for each sorted unique `excluded_hits` path.
    - `logical_id="GUARD-SCOPE-OUT:<path>"`, `evidence={"file": <path>, "violation": "out_of_scope"}` for each sorted unique `out_of_scope` path.
  - Validates `guard_result` (if provided) as a `dict` with valid `level` in `{"clear", "warn", "escalate", "halt"}` and non-negative exact `int` fields `effective_strikes` and `remaining_before_halt`, adding `"guard_tier"` to `checked_scope`, and emitting a `confirmed_by="rule"`, `status="open"` finding whenever `level != "clear"`:
    - `logical_id="GUARD-TIER-<LEVEL>"`, `summary="Product guard reached level '<level>' with <strikes> strike(s)"`, `evidence={"level": ..., "effective_strikes": ..., "remaining_before_halt": ..., "requires_human": ..., "halted": ...}`.
  - Delegates final assembly and SHA-256 fingerprinting directly to `fact_envelope_core.normalize_envelope(source, schema_version, checked_scope, unchecked, findings)`.

- **SPEC-GRD-07 (Determinism, Immutability, & Zero I/O)**:
  - Pure Python stdlib only (`re`, `typing.Any`) plus `zhiyi.core.fact_envelope_core`; zero filesystem, environment, wall-clock, network, or subprocess access.
  - No function may mutate caller-supplied lists or dicts or retain module-level mutable state.

## Boundaries & Non-Goals

- Does NOT run `git diff`, inspect the filesystem, or read `.gitignore` / `zhiyi.toml` from disk.
- Does NOT persist strike history across runs (callers supply the event sequence; Layer-2 runners handle persistence).
