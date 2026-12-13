# structure_map_parser

## Goal
Provide a pure, zero-I/O Python parser and validator for bilingual Zhiyi `structure_map.md` / `結構圖.md` files, serving as the single source of truth for section structure, unread/placeholder checks, unit list extraction, and dependency DAG validation.

## Scope
- Input: raw markdown string `text: str` (never raises on arbitrary text).
- Output:
  - `find_placeholder_marker(text: str) -> str | None`
  - `parse_structure_map(text: str) -> dict` returning `{"sections": dict[str, str], "units": list[dict], "errors": list[str]}`
- Zero filesystem I/O, zero subprocess calls, Python stdlib only (`re`, `graphlib`).
- Complexity limit: every Python function MUST have CCN <= 6, nesting <= 3, <= 25 lines.

## Requirements
1. `find_placeholder_marker(text: str) -> str | None` iterates over the unedited `init-product` template markers `("Describe a well-built peer product's layering", "請填寫一個成熟同類產品的結構拆法")` in tuple order and returns the first marker in that tuple that appears as a substring of `text` (regardless of its character offset in `text`), or `None` if none is present.
2. `split_h2_sections(text: str) -> dict[str, str]` splits `text` by lines starting with `"## "` (exact prefix, level-2 headings only), using `line[3:].strip()` as the section title and joining subsequent lines until the next `"## "` heading with `"\n"`, then `.strip()`ping the body. Lines before the first `"## "` heading are ignored. If a heading title repeats, the later one replaces the earlier one.
3. Required bilingual sections are matched case-insensitively by substring against the section titles from Requirement 2 in this exact order:
   - key `"參考"`: keywords `("參考", "reference")`, label `"1. Reference Structure / 參考的結構"`
   - key `"現在"`: keywords `("現在", "current")`, label `"2. Current Structure / 現在的結構"`
   - key `"合我們需要"`: keywords `("合我們需要", "target", "desired")`, label `"3. Target Structure / 合我們需要的結構"`
   - key `"拆成的單元"`: keywords `("拆成的單元", "units", "modules")`, label `"4. Units / 拆成的單元"`
   For each required section, the first title whose lowercased text contains any keyword is selected. If no matching section exists or its stripped body is empty, append `f"結構圖.md / structure_map.md 缺少或空白段落：「## {label}」"` to `errors`; otherwise store `matched[key] = body`.
4. For keys `"參考"` and `"現在"` in `matched`, if `"沒讀"` or `"TODO: unread"` appears in `matched[key]`, append `f"結構圖.md「{key}」段落仍含「沒讀」，必須實際讀過才能開工"` to `errors`.
5. `placeholder_errors(text: str) -> list[str]` calls `find_placeholder_marker(text)` and returns `[f"structure_map.md still contains unedited placeholder ({marker!r}); follow skills/structure-map/SKILL.md"]` when a marker is found, else `[]`. Note: `parse_structure_map` does NOT call `placeholder_errors` (out-of-the-box `init-product` templates must still pass KP1 `check-prep`; `architect_direct` calls `find_placeholder_marker` / `placeholder_errors` before running Architect).
6. When `"拆成的單元"` is present in `matched`, parse each non-empty stripped line against the unit-row pattern: a **required** leading list marker (`\d+[.、]` or `[-*]`) followed by optional whitespace (`\s*`, so Chinese `1、核心` without space matches), optional backticks around unit name (`[A-Za-z0-9_\u4e00-\u9fff-]+`), parenthesized metadata in ASCII `(...)` or full-width `（...）`, ASCII `:` or full-width `：`, and non-empty description. Prose lines without a leading list marker (e.g. `Note (x): y`) MUST NOT match and are skipped. For each matched line, extract `deps`: split `meta` on `[｜|；;]`, find segments containing `"依賴"` or `"dep"` (case-insensitive) that contain `:` or `：`, take the right-hand side of the first colon, split on `[、,，\s]+`, strip `` ` `` and spaces from each token, and keep tokens whose lowercased value is not in `("無", "沒有", "none", "-")`. Append `{"name": uname, "meta": meta, "deps": deps, "desc": desc}` to `units`. If `"拆成的單元"` is in `matched` and `units` is empty, append `"結構圖.md / structure_map.md「拆成的單元 / Units」沒有讀到任何標準單元列（格式：`1. <unit> (lang: python | deps: none): responsibility`）"` to `errors`.
7. Validate `units` dependency graph:
   - Duplicate unit names: if a unit name appears more than once in `units`, append `f"結構圖.md 單元名稱重複：「{uname}」"` to `errors` (once per duplicate name).
   - Unknown dependencies: build the set of declared unit names; for every unit and every `d` in `u["deps"]`, if `d` is not in declared names, append `f"結構圖.md 單元「{u['name']}」依賴未知的單元「{d}」"` to `errors`.
   - Cycle detection: build a graph mapping each unit name to its known dependencies (excluding unknown deps so `TopologicalSorter` only tests declared nodes) and call `graphlib.TopologicalSorter(graph).prepare()`. On `graphlib.CycleError as exc`, append `f"結構圖.md 單元依賴出現循環（涉及「{exc.args[1][0]}」）"` to `errors`.
8. `parse_structure_map(text: str) -> dict` orchestrates Requirements 2, 3, 4, 6, and 7 (excluding Requirement 5's placeholder check so out-of-the-box `init-product` templates pass KP1 `check-prep`) and returns `{"sections": matched, "units": units, "errors": errors}`. It must never raise an exception on any `str` input (including empty string, malformed headings, or arbitrary fuzz input).
