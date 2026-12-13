# architect_guards Design

Pure, zero-I/O helpers used by `zhiyi/pipeline/architect_direct.py`. No imports beyond
`from __future__ import annotations`; every function accepts/returns JSON-serializable values only.

### validate_only_preflight
- 拿到：`only_list: list[str]`, `design_exists: bool`, `design_fname: str`
- 交出：`None`
- 要做的事：用单个 `if` 判断 `only_list` 为真（非空列表）且 `design_exists` 为假；条件成立时 `raise ValueError(f"Cannot use --only before {design_fname} exists; run `zhiyi architect <folder>` first.")`；否则 `return None`。
- 例子：`validate_only_preflight([], False, "design.md")` → `None`；`validate_only_preflight(["a"], True, "design.md")` → `None`；`validate_only_preflight(["a"], False, "design.md")` → raises `ValueError("Cannot use --only before design.md exists; run `zhiyi architect <folder>` first.")`。

### build_usage_detail
- 拿到：`stage: str`, `finish: str | None`, `only_list: list[str]`, `has_orig: bool`
- 交出：`str`
- 要做的事：令 `parts = [f"stage={stage}"]`；若 `finish` 为真（非空字符串、非 None）则 `parts.append(f"finish={finish}")`；若 `has_orig` 为真则 `parts.append(f"only={','.join(only_list)}")`；`return ",".join(parts)`。
- 例子：`build_usage_detail("draft", None, [], False)` → `"stage=draft"`；`build_usage_detail("draft", "stop", ["a","b"], True)` → `"stage=draft,finish=stop,only=a,b"`；`build_usage_detail("draft", "", ["a"], False)` → `"stage=draft"`。

### check_truncation
- 拿到：`finish_reason: str | None`, `out_tokens: int | None`, `is_json: bool`
- 交出：`str | None`
- 要做的事：若 `finish_reason != "length"` 则 `return None`；令 `tokens = int(out_tokens or 0)`；若 `is_json` 为真则 `return f"[ARCHITECT WARNING] JSON output truncated (finish_reason=length, out_tokens={tokens})."`；否则 `return f"[ARCHITECT WARNING] Output truncated (finish_reason=length, out_tokens={tokens}) — split this unit into smaller units (<= 12 functions)."`。
- 例子：`check_truncation("stop", 100, False)` → `None`；`check_truncation(None, None, False)` → `None`；`check_truncation("length", 500, True)` → `"[ARCHITECT WARNING] JSON output truncated (finish_reason=length, out_tokens=500)."`；`check_truncation("length", None, False)` → `"[ARCHITECT WARNING] Output truncated (finish_reason=length, out_tokens=0) — split this unit into smaller units (<= 12 functions)."`。

### is_valid_cases_payload
- 拿到：`obj: object`
- 交出：`bool`
- 要做的事：若 `not isinstance(obj, dict)` 则 `return False`；令 `items = obj.get("題")`；若 `not isinstance(items, list)` 则 `return False`；`return len(items) >= 2`。
- 例子：`is_valid_cases_payload({"題": [1, 2]})` → `True`；`is_valid_cases_payload({"題": [1]})` → `False`；`is_valid_cases_payload({"題": "x"})` → `False`；`is_valid_cases_payload([])` → `False`；`is_valid_cases_payload(None)` → `False`。

## Requirement Coverage
- 1: validate_only_preflight
- 2: build_usage_detail
- 3: check_truncation
- 4: is_valid_cases_payload
