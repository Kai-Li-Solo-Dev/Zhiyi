from __future__ import annotations


def validate_only_preflight(only_list, design_exists, design_fname):
    if only_list and not design_exists:
        raise ValueError(f"Cannot use --only before {design_fname} exists; run `zhiyi architect <folder>` first.")
    return None


def build_usage_detail(stage, finish, only_list, has_orig):
    parts = [f"stage={stage}"]
    if finish:
        parts.append(f"finish={finish}")
    if has_orig:
        parts.append(f"only={','.join(only_list)}")
    return ",".join(parts)


def check_truncation(finish_reason, out_tokens, is_json):
    if finish_reason != "length":
        return None
    tokens = int(out_tokens or 0)
    if is_json:
        return f"[ARCHITECT WARNING] JSON output truncated (finish_reason=length, out_tokens={tokens})."
    return f"[ARCHITECT WARNING] Output truncated (finish_reason=length, out_tokens={tokens}) — split this unit into smaller units (<= 12 functions)."


def is_valid_cases_payload(obj):
    if not isinstance(obj, dict):
        return False
    items = obj.get("題")
    if not isinstance(items, list):
        return False
    return len(items) >= 2
