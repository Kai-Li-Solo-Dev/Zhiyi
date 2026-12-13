# zhiyi-parse-map Structure Map

Zhiyi issue #30: `parse_structure_map` (`zhiyi/pipeline/kp_prep.py`, lines 104-195) is a 92-line function with cyclomatic complexity 30 (second most complex function remaining after `precheck_all` was rebuilt in PR #58). Scope agreed with Kai (2026-12-10): rebuild `parse_structure_map` as a pure unit and unify the duplicated template-placeholder check from `architect_direct._require_real_structure_map` so all `structure_map.md` contract checks have one source of truth.

## 1. Reference Structure

Start from what Zhiyi needs, then the stdlib/reference concepts that serve it (all files actually read on disk):

| Our need | Reference concept | Where it is proven (files read) | Why it is a reference for us |
|---|---|---|---|
| Separate structural document sectioning from semantic validation | Stage 1 splits sections into a mapping; later stages validate fields on that mapping | Python stdlib `configparser` (`/usr/lib/python3.14/configparser.py`, `_read` / `_read_inner`): structural line-to-section parsing is isolated from downstream key lookup | Prevents section scanning, keyword matching, and error formatting from nesting in one loop |
| Validate unit dependency graph (cycle detection) without hand-rolled DFS | Reuse stdlib DAG checker (`TopologicalSorter.prepare` -> `CycleError`) | Python stdlib `graphlib` (`/usr/lib/python3.14/graphlib.py`, lines 86-111 `TopologicalSorter.prepare`): builds graph edges and raises `CycleError("nodes are in a cycle", cycle)` | Eliminates the 20-line nested `visiting`/`visited` `dfs` closure and guarantees standard cycle detection |

Where the reference does not fit Zhiyi:
1. `configparser` parses INI `key = value` pairs; Zhiyi's `structure_map.md` is bilingual Markdown (`## ` sections + numbered/bulleted unit rows). Only the structural-split vs. semantic-check separation applies.
2. `graphlib.TopologicalSorter` does not reject unknown dependency names (it auto-creates predecessor nodes); unknown-dependency checking stays an explicit 3-line set-membership pass before calling `TopologicalSorter`.

## 2. Current Structure

`parse_structure_map` in `zhiyi/pipeline/kp_prep.py` (lines 104-195, CC 30) mixes four responsibilities in one body:
1. Split Markdown `## ` lines into `{title: body}`.
2. Match 4 required bilingual sections (`參考/reference`, `現在/current`, `合我們需要/target/desired`, `拆成的單元/units/modules`) and reject the bilingual unread markers in sections 1-2.
3. Parse unit rows in section 4 (`1. <name> (meta): desc`), split `meta` on `｜|；;`, extract `deps` after `依賴`/`dep`, filter `無`/`沒有`/`none`/`-`.
4. Validate unknown dependencies and run a hand-rolled nested `dfs(node)` for cycles.

Duplicated rule found upstream:
- `zhiyi/pipeline/architect_direct.py` (`_require_real_structure_map`, lines 153-172) separately re-reads `structure_map.md` to check `PLACEHOLDER_SMAP_MARKERS` (the two unedited `init-product` template placeholder strings). `check-prep` does not catch unedited templates; they only fail later at `zhiyi architect`.

Callers (4 production callers + 2 test suites, all consuming the exact contract):
- `kp_prep.check_prep` (`kp_prep.py:337`): reads `errors` and `units` (names).
- `guard.verify_harness_provenance` (`guard.py:414`): reads `units` (names).
- `passed_functions._unit_order_from_structure_map` (`passed_functions.py:147`): reads `units` (ordered names).
- `status_io._scan_product` (`status_io.py:137`): reads `units` (ordered names).
- `tests/test_stability_standards.py`:
  - `test_fuzz_parse_structure_map` (line 405): arbitrary text must never raise; returns `dict` with `"errors"` and `"units"`.
  - `_require_real_structure_map` test (line 386): unedited `init_product` template must raise `ValueError` matching `"structure-map/SKILL.md"`.

## 3. Target Structure

Side by side:

| Need | Reference | Current | Target |
|---|---|---|---|
| Section splitting | Isolated structural pass (`configparser._read`) | Inline loop inside `parse_structure_map` | Pure helper `split_h2_sections(text) -> dict[str, str]` |
| Required sections + unread + placeholder check | Data-driven rule table | Nested loops in `kp_prep.py` + separate check in `architect_direct.py` | Pure helper in `structure_map_parser` checking required sections, `"沒讀"`/`"TODO: unread"`, and `PLACEHOLDER_SMAP_MARKERS` (one source of truth) |
| Unit row & deps extraction | Isolated line parser | Nested regex/split loops inside `parse_structure_map` | Pure helpers `parse_unit_line(line)` + `parse_units_section(body)` |
| DAG cycle check | `graphlib.TopologicalSorter.prepare` | 20-line nested `dfs` closure | Pure helper `validate_unit_deps(units)` using set membership + `graphlib.TopologicalSorter` |
| Shell integration | Thin wrapper | 92-line monolithic `parse_structure_map` | `kp_prep.parse_structure_map(text)` is a 1-line delegate to `zhiyi.pipeline.structure_map_parser.parse_structure_map(text)`; `architect_direct._require_real_structure_map` checks the shared placeholder helper instead of duplicating marker strings |

Basic programming ideas used: single source of truth for `structure_map.md` rules; separate structural parsing from semantic validation; reuse stdlib `graphlib.TopologicalSorter` instead of hand-rolling DFS; preserve exact return contract so all 4 callers stay untouched.

**Public contract (100% backward compatible):**
- `parse_structure_map(text: str) -> dict` returning `{"sections": dict[str, str], "units": list[dict], "errors": list[str]}` (never raises on arbitrary text).
- Each unit dict: `{"name": str, "meta": str, "deps": list[str], "desc": str}`.
- `find_placeholder_marker(text: str) -> str | None`: returns the first matched unedited template marker (from `PLACEHOLDER_SMAP_MARKERS`) or `None`. It is exported as the single source of truth for `architect_direct._require_real_structure_map` (blocking before `architect`), while `parse_structure_map` itself does NOT treat init-product placeholders as KP1 errors so out-of-the-box `init-product` -> `check-prep` continues to pass.

**Baseline (must not lose any existing check):**
- All 4 required bilingual sections checked; missing/blank recorded in `errors`.
- `"沒讀"` / `"TODO: unread"` in sections 1-2 recorded in `errors`.
- Unit list regex supports numbered (`1.`, `1、`) and bulleted (`-`, `*`), optional backticks, full-width/ASCII parentheses and colons, Chinese/ASCII unit names.
- Dependency tokens split on `｜|；;` and `、,，\s`, ignoring `無`/`沒有`/`none`/`-`.
- Empty units section recorded in `errors`; unknown dependency recorded in `errors`; dependency cycle recorded in `errors`.
- Fuzz safety: arbitrary strings (including empty, binary-like, malformed regex triggers) never crash.
- Unedited `init-product` template placeholders are caught by `find_placeholder_marker` / `_require_real_structure_map` before Architect (raising `ValueError` matching `"structure-map/SKILL.md"`), while out-of-the-box `init-product` -> `check-prep` continues to pass.

**Seam dry-run (real input -> entry functions -> callers):**
Input: `text` with `## 1. Reference Structure` (real text), `## 2. Current Structure` (real text), `## 3. Target Structure` (real text), `## 4. Units` containing `1. core (lang: python | deps: none): pure` and `2. app (lang: python | deps: core): wiring`.
1. `kp_prep.parse_structure_map(text)` (thin shell, 1 line) -> delegates to `zhiyi.pipeline.structure_map_parser.parse_structure_map(text)`.
2. `split_h2_sections(text)` -> `{"1. Reference Structure": "...", "2. Current Structure": "...", "3. Target Structure": "...", "4. Units": "1. core ..."}` (CC <= 4).
3. `match_required_sections(sec_text)` -> `(matched_dict, section_errors)` including unread checks (CC <= 5). Separately, `architect_direct._require_real_structure_map` calls `find_placeholder_marker(text)` on the full raw text before Architect runs.
4. `parse_units_section(matched["拆成的單元"])` -> `([{"name": "core", "meta": "lang: python | deps: none", "deps": [], "desc": "pure"}, {"name": "app", ...}], [])` (CC <= 5).
5. `validate_unit_deps(units)` -> checks duplicate unit names (records error if duplicated), checks `d in by_name`, runs `TopologicalSorter({u["name"]: u["deps"] for u in units}).prepare()` and on `CycleError` appends `f"結構圖.md 單元依賴出現循環（涉及「{exc.args[1][0]}」）"` -> `[]` (CC <= 5).
6. Returns `{"sections": matched, "units": units, "errors": []}` -> consumed directly by `kp_prep.check_prep`, `guard.verify_harness_provenance`, `passed_functions._unit_order_from_structure_map`, and `status_io._scan_product`.

## 4. Units
1. structure_map_parser (lang: python | deps: none): Pure parser and validator for bilingual structure_map.md / 結構圖.md: splits ## sections, checks required sections, unread markers, and unedited template placeholders, parses unit rows and dependency tokens, and validates unknown dependencies and DAG cycles via graphlib.TopologicalSorter; zero I/O, never raises on arbitrary text
