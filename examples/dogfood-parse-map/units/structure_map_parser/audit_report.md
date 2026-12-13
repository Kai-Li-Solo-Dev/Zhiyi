[PASS] kp-audit structure_map_parser (103.0s)

0. Spec Self-Contradictions & Precision Traps:
- REQ-6: "take the right-hand side of the first colon". `design.md` specifies `rhs = "".join(re.split(r"[:：]", seg, maxsplit=1)[1:])`. If a segment is `deps: a:b`, `maxsplit=1` results in `rhs` being `a:b`. This correctly captures the "right-hand side of the first colon" as a single string before the subsequent tokenization.
- REQ-3: "first title whose lowercased text contains any keyword is selected". `design.md` specifies "select the first title in `sections` iteration order". Since `split_h2_sections` preserves first-occurrence order, these are consistent.
- REQ-8: "never raise an exception". `design.md` specifies "all helpers are total".

1. Field / Naming / Spec Drift:
- All function signatures and return types in `design.md` match `spec.md`.
- `find_placeholder_marker` correctly returns `str | None`.
- `parse_structure_map` correctly returns `dict` with the specified keys.

2. Redundancy or Over-Engineering:
- `find_placeholder_marker` is correctly centralized to serve both `placeholder_errors` and `architect_direct`.
- `validate_unit_deps` correctly delegates to three specific error-checking helpers to avoid logic duplication.

3. Business Logic / Mutual-Exclusion Bugs:
- `parse_structure_map` correctly excludes `placeholder_errors` to satisfy the requirement that `init-product` templates pass KP1.
- `cycle_errors` correctly excludes unknown dependencies from the `TopologicalSorter` graph to prevent false positives on missing nodes.
- `duplicate_name_errors` uses `dict.fromkeys` to ensure that only the first occurrence of a duplicate name is reported, as per the "once per duplicate name" rule.

4. Missing Critical Edge-Case Tests:
- `split_h2_sections`: Covers empty, no headings, repeated headings, level-3 headings, missing space, bare `##`, indented `##`, middle `##`, and CRLF.
- `match_required_sections`: Covers empty dict, case-insensitive, Chinese keywords, missing sections, empty bodies, first-match wins, and whitespace-only bodies.
- `parse_meta_deps`: Covers no colon, multiple colons, `deps: none`, `依賴：無`, `deps: -, x`, `DEPS: None`, and `deps: a, a`.
- `parse_unit_line`: Covers no list marker, prose lines, missing meta, missing colon, invalid name chars, nested parens, and empty descriptions.
- `cycle_errors`: Covers self-loops, two-node cycles, three-node cycles, diamond DAGs, and unknown deps.
- `parse_structure_map`: Covers empty string, unread markers, placeholders (not reported), and cycles.

5. Requirement-by-Requirement Audit:
REQ-1: PASS - `find_placeholder_marker` implements tuple-order substring check as specified.
REQ-2: PASS - `split_h2_sections` uses `re.split` with `^## ` and handles title/body stripping and overwriting.
REQ-3: PASS - `match_required_sections` uses regex alternation for keywords and handles missing/empty bodies.
REQ-4: PASS - `unread_errors` checks `UNREAD_CHECK_KEYS` and `UNREAD_MARKERS` in `matched` dict.
REQ-5: PASS - `placeholder_errors` calls `find_placeholder_marker` and formats the specific error string.
REQ-6: PASS - `parse_units_section` / `parse_unit_line` / `parse_meta_deps` implement the complex regex and token filtering rules.
REQ-7: PASS - `validate_unit_deps` aggregates duplicate, unknown, and cycle errors in the correct order.
REQ-8: PASS - `parse_structure_map` orchestrates all steps, handles the "no placeholder" rule, and ensures total function safety.

VERDICT: PASS

---
Next: `zhiyi build-unit /home/kai/products/zhiyi-parse-map/units/structure_map_parser`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
