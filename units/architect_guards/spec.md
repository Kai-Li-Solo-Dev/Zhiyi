# architect_guards Specification

## Goal
Pure, zero-I/O guard and formatting helpers for `zhiyi/pipeline/architect_direct.py` so `run_direct` stays simple and below its complexity ratchet baseline.

## Requirements
1. **Preflight guard for `--only` (`validate_only_preflight`)**:
   - Signature: `validate_only_preflight(only_list: list[str], design_exists: bool, design_fname: str) -> None`.
   - If `only_list` is non-empty and `not design_exists`, raise `ValueError` with message:
     `f"Cannot use --only before {design_fname} exists; run `zhiyi architect <folder>` first."`
   - Otherwise return `None`.

2. **Usage detail string builder (`build_usage_detail`)**:
   - Signature: `build_usage_detail(stage: str, finish: str | None, only_list: list[str], has_orig: bool) -> str`.
   - Start with `f"stage={stage}"`.
   - If `finish` is truthy (non-empty string), append `f",finish={finish}"`.
   - If `has_orig` is truthy, append `f",only={','.join(only_list)}"`.
   - Return the resulting string.

3. **Truncation warning detector (`check_truncation`)**:
   - Signature: `check_truncation(finish_reason: str | None, out_tokens: int | None, is_json: bool) -> str | None`.
   - If `finish_reason != "length"`, return `None`.
   - Convert `tokens = int(out_tokens or 0)`.
   - If `is_json` is `True`, return:
     `f"[ARCHITECT WARNING] JSON output truncated (finish_reason=length, out_tokens={tokens})."`
   - Otherwise return:
     `f"[ARCHITECT WARNING] Output truncated (finish_reason=length, out_tokens={tokens}) — split this unit into smaller units (<= 12 functions)."`

4. **Case-file JSON payload validator (`is_valid_cases_payload`)**:
   - Signature: `is_valid_cases_payload(obj: object) -> bool`.
   - Return `True` if and only if `isinstance(obj, dict)`, `isinstance(obj.get("題"), list)`, and `len(obj["題"]) >= 2`.
   - Otherwise return `False`.

## Scope & Boundaries
- Pure Python logic only: zero disk I/O, zero network, zero subprocesses, zero external dependencies.
- Every function accepts and returns only JSON-serializable values.
