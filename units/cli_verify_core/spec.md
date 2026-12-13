# cli_verify_core Specification

## Goal
Pure, zero-I/O helpers for KP2b audit PASS verdict detection (supporting both `[PASS]` headers and `VERDICT: PASS`) and single-line subcommand stdout/stderr summarization (parsing JSON objects cleanly instead of slicing `{`) for `zhiyi/status_io.py` and `zhiyi/cli/commands_v2.py`.

## Requirements

1. **Detect KP2b audit PASS verdict (`is_audit_pass`)**:
   - Signature: `is_audit_pass(text: str) -> bool`.
   - If `not isinstance(text, str)`: return `False`.
   - Extract non-empty stripped lines from `text`. If empty: return `False`.
   - Return `True` if line 0 starts with `"[PASS]"` or `line0.upper().startswith("VERDICT: PASS")`, OR if any non-empty line matches `re.fullmatch(r"VERDICT:\s*PASS", line, re.IGNORECASE)`.
   - Otherwise return `False`.

2. **Summarize subcommand stdout/stderr (`summarize_subcmd_output`)**:
   - Signature: `summarize_subcmd_output(stdout: str, stderr: str) -> str`.
   - Pick `raw = (stdout if isinstance(stdout, str) and stdout.strip() else (stderr if isinstance(stderr, str) else "")).strip()`.
   - If `not raw`: return `"(no output)"`.
   - If `raw.startswith("{")`, parse JSON with `json.loads(raw)`:
     - If decoded value is a `dict`:
       - If `"summary"` is a `dict` containing a non-empty string `"text"`: return `str(summary["text"]).splitlines()[0]`.
       - Else if `"summary"` is a non-empty string: return `summary.splitlines()[0]`.
       - Else if `"headline"` is a non-empty string: return `headline.splitlines()[0]`.
       - Else if `"passed"` is a `bool` or `"ok"` is a `bool`:
         - `flag = obj["passed"] if isinstance(obj.get("passed"), bool) else obj["ok"]`
         - `count = len(first_list)` where `first_list` is the first value among `obj.get("errors")`, `obj.get("issues")`, `obj.get("findings")` that is a `list` (or `[]` if none).
         - Return `f"{'PASS' if flag else 'FAIL'} ({count} finding(s))"`.
   - Otherwise (non-JSON, invalid JSON, or JSON dict with none of the above keys): return `raw.splitlines()[0]`.
   - Decompose into small helpers (e.g. `_parse_json_obj`, `_summarize_json_obj`, `_count_findings`) so every function stays at `C901 <= 6`, `nesting <= 3`, `<= 25 lines` (total ~4–6 functions).

## Scope & Boundaries
- Pure Python 3.11+ standard library only (`json`, `re`); zero disk I/O, zero subprocesses, zero external dependencies.
- Complexity limits: every function MUST stay at `C901 <= 6`, `nesting <= 3`, `<= 25 lines`.
- Every public function accepts and returns only JSON-serializable values.
