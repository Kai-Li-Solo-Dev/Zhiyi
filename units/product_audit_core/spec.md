# product_audit_core Specification

## Goal
Pure, zero-I/O product-level audit helpers for `zhiyi/pipeline/product_audit.py` to detect cross-unit contract drift, dead/one-sided classifications in core engines, and E2E isolation/lifecycle gaps across any Zhiyi-managed repository.

## Requirements
1. **Parse unit dependency DAG (`parse_unit_deps`)**:
   - Signature: `parse_unit_deps(smap_text: str) -> dict[str, list[str]]`.
   - If `smap_text` is not a `str`, return `{}`.
   - Match lines of the form `<digits>. <unit_name> (... deps: <raw>)` (case-insensitive on `deps:`).
   - If `<raw>` stripped and lowercased is in `{"none", "無", "-"}`, map `unit_name` to `[]`; otherwise split by `,`, strip each item, keep non-empty items in order.
   - Return `{unit_name: deps_list}`.

2. **Compute transitive upstream ancestors (`transitive_ancestors`)**:
   - Signature: `transitive_ancestors(unit: str, deps: dict[str, list[str]]) -> list[str]`.
   - Traverse `deps` starting from `deps.get(unit, [])` using a cycle-safe DFS/BFS (never infinite-loop on cyclic deps).
   - Return sorted unique list of all reachable upstream unit names (excluding `unit` itself unless explicitly reachable via another unit, or simply all visited reachable nodes sorted). Prefer excluding `unit` itself if a cycle points back to `unit`.

3. **Detect cross-unit contract drift (`check_contract_drift`)**:
   - Signature: `check_contract_drift(deps: dict[str, list[str]], unit_produced: dict[str, dict[str, list[str]]], unit_consumed: dict[str, dict[str, list[dict]]]) -> dict`.
   - Ignore generic user-dict field names in `{"raw", "service_owners", "mismatch_rules", "env", "kwargs"}`.
   - For each unit `u` in sorted `unit_consumed`:
     - Compute `ancestors = transitive_ancestors(u, deps)`. Skip if empty.
     - Aggregate all produced keys per `field` across all `anc` in `ancestors` (`valid_up`), and track sorted upstream unit names (`up_srcs`).
     - Also collect `valid_self` = keys that unit `u` itself produces for `field` (self-enriched schema).
     - For each `field, entries` in sorted `unit_consumed[u]`:
       - Skip if `field` is ignored or not in `valid_up`.
       - For each `entry` (`{"loc": str, "keys": list[str]}`), inspect keys in `entry["keys"]` that are NOT in `valid_up`:
         - If the key is in `valid_self`, record it in `self_added`.
         - Otherwise, record it as a ghost key with up to 5 locations (`loc`).
       - If any ghost keys exist, append `{"kind": "GHOST_INPUT_KEY", "downstream": u, "upstream": sorted_srcs, "field": field, "ghost_keys": ghosts_dict, "allowed_keys": sorted(valid_up | valid_self)}` to `ghost_keys`.
       - If any `self_added` keys exist, append `{"kind": "SELF_ENRICHED_SCHEMA", "unit": u, "field": field, "added_keys": sorted(self_added), "upstream_keys": sorted(valid_up)}` to `enriched`.
   - Return `{"ghost_keys": ghost_keys, "enriched": enriched}`.

4. **Check classification end-to-end flow (`check_classification_flow`)**:
   - Signature: `check_classification_flow(canonical_values: dict[str, list[str]], producers: dict[str, dict[str, list[str]]], reader_roles: dict[str, list[str]], engine_literals: list[str], shell_literals: list[str]) -> dict`.
   - Let `eng_set = set(engine_literals)`, `sh_set = set(shell_literals)`.
   - For each `field, values` in sorted `canonical_values`:
     - For each `val` in sorted unique `values`:
       - If `val not in eng_set`, append `{"kind": "ENGINE_DEAD_CLASSIFICATION", "field": field, "value": val, "producers": sorted(producers.get(field, {}).get(val, [])), "in_shell": val in sh_set}` to `engine_dead`.
   - For each boundary `b` in sorted unique `canonical_values.get("boundary", [])`:
     - Let `roles = sorted(set(reader_roles.get(b, [])))`.
     - If `roles == ["declare"]` or `roles == ["read"]`, AND `b not in eng_set`:
       - Append `{"kind": "ONE_SIDED_BOUNDARY", "boundary": b, "reader_roles_emitted": roles, "predicted_failure": "always unused_declaration" if roles == ["declare"] else "always missing_declaration"}` to `one_sided`.
   - Return `{"engine_dead": engine_dead, "one_sided": one_sided}`.

5. **Audit E2E isolation and lifecycle coverage (`audit_e2e_coverage`)**:
   - Signature: `audit_e2e_coverage(test_cases: list[dict], defined_cmds: list[str], defined_verdicts: list[str]) -> list[dict]`.
   - Each element in `test_cases` is `{"name": str, "files": list[str], "literals": list[str]}`.
   - Let `has_undecided_semantics = "undecided" in set(defined_verdicts)`.
   - For each `tc` in `test_cases`:
     - Collect `files = sorted(set(tc.get("files", [])))`, `lits = set(tc.get("literals", []))`, and accumulate into `all_lits`.
     - Only when `has_undecided_semantics` is `True`: if any file in `files` ends with `.sh`, `.tf`, or `.go` AND `len(files) >= 4`, append `{"kind": "MEGA_FIXTURE_BLIND_SPOT_MASKING", "test": str(tc.get("name", "")), "written_files": files}`.
     - If `"decide"` is in `lits` and `"stale_decisions"` is not in `lits`, append `{"kind": "MISSING_STATE_TRANSITION_TEST", "test": str(tc.get("name", "")), "command": "decide"}`.
   - If `len(test_cases) < 3`, append `{"kind": "THIN_E2E_SUITE", "test_method_count": len(test_cases), "tests": [str(tc.get("name", "")) for tc in test_cases]}`.
   - Compute `untested_cmds = sorted(c for c in set(defined_cmds) if c not in all_lits)`. If non-empty, append `{"kind": "UNTESTED_CLI_COMMANDS", "commands": untested_cmds}`.
   - Compute `untested_verdicts = sorted(v for v in set(defined_verdicts) if v not in all_lits)`. If non-empty, append `{"kind": "UNTESTED_CLOSED_SET_VERDICTS", "verdicts": untested_verdicts}`.
   - Return `findings`.

6. **Format audit summary (`format_audit_summary`)**:
   - Signature: `format_audit_summary(contract_res: dict, flow_res: dict, e2e_findings: list[dict], ast_findings: list[dict]) -> dict`.
   - Compute counts:
     - `contract_ghosts = len(contract_res.get("ghost_keys", []))`
     - `ast_ghosts = len(ast_findings)`
     - `one_sided_boundaries = len(flow_res.get("one_sided", []))`
     - `engine_dead_classes = len(flow_res.get("engine_dead", []))`
     - `e2e_gaps = len(e2e_findings)`
   - `ok = (contract_ghosts == 0) and (ast_ghosts == 0) and (one_sided_boundaries == 0) and (e2e_gaps == 0)`.
   - `status = "PASS" if ok else "FLAG"`.
   - `text = f"[{status}] Product Audit — contract_ghosts={contract_ghosts}, ast_ghosts={ast_ghosts}, one_sided_boundaries={one_sided_boundaries}, engine_dead_classes={engine_dead_classes}, e2e_gaps={e2e_gaps}"`.
   - Return `{"ok": ok, "status": status, "counts": {...}, "text": text}`.

## Scope & Boundaries
- Pure Python stdlib only (`re` if needed): zero disk I/O, zero network, zero subprocesses, zero external dependencies.
- Every function accepts and returns only JSON-serializable values.
- Keep each function simple and below Zhiyi's complexity comfort thresholds (decompose into small private helpers if needed).
