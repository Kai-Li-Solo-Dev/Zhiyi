[PASS] kp-audit product_audit_core (7.4s)

# Product Audit Core Audit

## 0. Spec Self-Contradictions & Precision Traps

**No internal contradictions found.** All functions have clear signatures, return types, and boundary conditions. No float-precision traps exist. Tie-breaking rules are explicitly defined (sorted output, deterministic iteration).

**No unratified boundary gaps** beyond what's deliberately accepted.

---

## 1. Field / Naming / Spec Drift

- **`check_contract_drift` spec**: `unit_consumed` is `dict[str, dict[str, list[dict]]]` — design.md matches.
- **`check_classification_flow` spec**: `producers` is `dict[str, dict[str, list[str]]]` — design.md matches.
- **`audit_e2e_coverage` spec**: `test_cases` elements have `"name": str, "files": list[str], "literals": list[str]` — design.md matches.
- **`format_audit_summary` spec**: returns `{"ok": bool, "status": str, "counts": dict, "text": str}` — design.md matches.

**No drift detected.**

---

## 2. Redundancy or Over-Engineering

- `_upstream_produced` is a small helper (7 lines) that could be inlined into `_process_unit`, but decomposition is reasonable for clarity.
- `_scan_field` and `_engine_dead` and `_one_sided` are appropriately factored.
- No over-engineering detected.

---

## 3. Business Logic / Mutual-Exclusion Bugs

### Loop termination / cycle safety
- `transitive_ancestors` uses `visited` set and `cur == unit` guard — cycle-safe. ✅
- `_process_unit` calls `transitive_ancestors` then `_upstream_produced` which calls `transitive_ancestors` again — **this is a double traversal**. For each unit `u`, ancestors are computed twice: once in `_process_unit` line 1, once inside `_upstream_produced`. This is inefficient but not a bug. Acceptable for pure core.

### Cross-function reuse
- `_process_unit` correctly passes `deps` to both `transitive_ancestors` and `_upstream_produced`. ✅

### Rounding rules
- No rounding involved. ✅

### `_audit_tc` logic
- `mega = all([has_undecided, len(files) >= 4, any(f.endswith(exts) for f in files)])` — correct. ✅
- `missing = all(["decide" in lits, "stale_decisions" not in lits])` — correct. ✅

### `audit_e2e_coverage` — `all_lits` accumulation
- `all_lits.update(lits)` where `lits` comes from `_audit_tc` return `[out, sorted(lits)]` — correct. ✅

---

## 4. Missing Critical Edge-Case Tests

### `parse_unit_deps`
- ✅ None deps, multiple deps, non-string, 無, dash, multiple lines, empty raw, non-matching lines — all covered.

### `transitive_ancestors`
- ✅ Simple chain, cycle excludes unit, empty deps, diamond, self cycle, cycle back to unit, unit not in deps — all covered.

### `_scan_field`
- ✅ Empty entries, all valid, self_added, ghost, ghost loc cap (5), ghost+self_added, multiple entries — all covered.

### `_upstream_produced`
- ✅ Aggregate, empty, no ancestors, dedup, cycle, ignore self — all covered.

### `_process_unit`
- ✅ No ancestors, ghost, self-enriched, ignored fields, field not in upstream, ghost+enriched — all covered.

### `check_contract_drift`
- ✅ Empty, ghost, self-enriched, multiple units sorted, ignored field, no ancestors, cycle-safe, both ghost+enriched — all covered.

### `_engine_dead`
- ✅ Single field, empty, multi-field sorted/dedup, all in engine — all covered.

### `_one_sided`
- ✅ Declare only, boundary in engine, read only dedup, no boundary field — all covered.

### `check_classification_flow`
- ✅ Both engine_dead+one_sided, empty, multi-field sorted, all covered — all covered.

### `_audit_tc`
- ✅ Mega+missing, no finding, has_undecided=false, files<4, no .sh/.tf/.go, decide+stale_decisions, empty tc — all covered.

### `audit_e2e_coverage`
- ✅ Two cases (thin), empty suite, exactly three covered, no undecided suppresses mega, undecided mega boundary, thin with untested — all covered.

### `format_audit_summary`
- ✅ Flag, all empty pass, ast_ghosts only, one_sided only, multiple counts — all covered.

**No missing critical edge-case tests detected.**

---

## 5. Requirement-by-Requirement Audit

**REQ-1: PASS** — `parse_unit_deps` implemented with regex matching, non-string guard, case-insensitive `deps:`, `none`/`無`/`-` handling, comma-split. All test cases cover spec clauses.

**REQ-2: PASS** — `transitive_ancestors` implemented with DFS, cycle-safe via `visited` set and `cur == unit` guard, returns sorted unique list excluding `unit` itself. All test cases cover spec clauses.

**REQ-3: PASS** — `check_contract_drift` implemented with `_process_unit`, `_scan_field`, `_upstream_produced`. Ignores `IGNORED_FIELDS`. Ghost key detection with 5-location cap. Self-enriched schema detection. All test cases cover spec clauses.

**REQ-4: PASS** — `check_classification_flow` implemented with `_engine_dead` and `_one_sided`. Engine dead detection for values not in `engine_literals`. One-sided boundary detection for `["declare"]` or `["read"]` roles. All test cases cover spec clauses.

**REQ-5: PASS** — `audit_e2e_coverage` implemented with `_audit_tc`. Mega fixture detection (has_undecided + >=4 files + .sh/.tf/.go). Missing state transition detection (decide without stale_decisions). Thin suite (<3 cases). Untested commands/verdicts. All test cases cover spec clauses.

**REQ-6: PASS** — `format_audit_summary` implemented with correct counts, `ok` logic (contract_ghosts + ast_ghosts + one_sided_boundaries + e2e_gaps), status string, and text format. All test cases cover spec clauses.

---

**VERDICT: PASS**

---
Next: `zhiyi build-unit /home/kai/repos/Zhiyi/units/product_audit_core`
[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function.
