# scope_core Specification

## Background & Goal
Pure Python 3.12+ core module (`zhiyi/guard/scope_core.py`) for Zhiyi's single-task change-boundary guard (Brownfield / Scope-Locked Mode).
Its goal is to deterministically evaluate touched Git paths against `allow` and `forbid` glob patterns, parse NUL-delimited `git diff --name-status -z -M -C` output (including renames/copies), extract recent `FLAG`/`BLOCK` alerts from JSONL event lines, and format human-readable violation messages.

## Scope & Boundaries
- **In scope**: Pure, stateless Python functions using only standard library (`json`, `re`).
- **Out of scope**: Git subprocess execution, reading/writing `.git/zhiyi-scope.json`, desktop notifications (`notify-send`/`osascript`), and CLI argument parsing (all handled by the thin I/O shell `zhiyi/guard/scope.py`).
- **Constraints**:
  - Python 3.12+ compatible (MUST NOT use `PurePosixPath.full_match` or `fnmatch`).
  - Keep every function within Zhiyi Python complexity limits (CCN <= 6, max nesting <= 3, <= 25 lines; small private helpers allowed if needed).

## Requirements

1. **`match_scope_pattern(path: str, pattern: str) -> bool`**:
   - Normalize both `path` and `pattern` by stripping surrounding whitespace, replacing `\` with `/`, stripping repeated leading `./`, and stripping leading `/`.
   - If either normalized string is empty, return `False`.
   - Strictly case-sensitive (`Src/App.py` does NOT match `src/app.py`).
   - A trailing `/` in `pattern` means directory prefix (equivalent to appending `**`, e.g. `src/legacy/` matches `src/legacy/auth.py` and `src/legacy/a/b.py`).
   - Segment-aware POSIX glob rules:
     - `**/` matches zero or more directory segments (`(?:[^/]+/)*`).
     - `**` matches any characters including `/` (`.*`).
     - `*` matches zero or more characters within a single path segment ONLY (`[^/]*`, MUST NOT cross `/`).
     - `?` matches any single non-`/` character (`[^/]`).
     - All other regex metacharacters (`.`, `+`, `(`, `)`, `[`, `]`, etc.) are matched literally via `re.escape`.

2. **`check_paths(touched: list[str], allow: list[str], forbid: list[str]) -> dict`**:
   - Normalize each non-empty path in `touched` (same normalization as REQ 1), deduplicate, and sort ascending.
   - Ignore blank/whitespace-only entries in `allow` and `forbid`.
   - Precedence: `forbid` ALWAYS overrides `allow`. If a path matches any pattern in `forbid`, add it to `forbidden`. Otherwise, if `allow` is non-empty (whitelist mode) and the path does NOT match any pattern in `allow`, add it to `out_of_scope`. If `allow` is empty (blacklist mode), only `forbid` paths are flagged.
   - Return `{"ok": (not forbidden and not out_of_scope), "forbidden": forbidden, "out_of_scope": out_of_scope}`.

3. **`parse_name_status_z(raw_text: str) -> list[str]`**:
   - Parse NUL-delimited (`\0`) output from `git diff --name-status -z -M -C`.
   - Normal entries come in pairs `(status, path)`; rename/copy entries where `status` starts with `R` or `C` come in triples `(status, src_path, dst_path)`.
   - Return a list of all non-empty paths encountered (keeping BOTH `src_path` and `dst_path` for renames/copies). Ignore the trailing empty string after a final `\0`.

4. **`extract_recent_alerts(jsonl_lines: list[str], limit: int) -> list[dict]`**:
   - Scan `jsonl_lines` in order, skipping blank lines and malformed JSON without raising.
   - Ignore parsed values that are not `dict`.
   - Whenever `event.get("action") == "scope_set"`, reset accumulated alerts to `[]`.
   - Whenever `event.get("level") in ("FLAG", "BLOCK")`, append `event` to accumulated alerts.
   - If `limit <= 0`, return `[]`; otherwise return the last `limit` alerts (`alerts[-limit:]`).

5. **`format_violation_msg(prefix: str, result: dict) -> str`**:
   - Read `forbidden = result.get("forbidden") or []` and `out_of_scope = result.get("out_of_scope") or []`.
   - Include `"forbidden: " + ", ".join(forbidden)` when `forbidden` is non-empty.
   - Include `"out-of-scope: " + ", ".join(out_of_scope)` when `out_of_scope` is non-empty.
   - Join non-empty parts with `"; "` and return `f"{prefix} Scope boundary violated ({'; '.join(parts)})"`.
