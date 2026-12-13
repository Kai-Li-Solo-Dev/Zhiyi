import re

IGNORED_FIELDS = frozenset({"raw", "service_owners", "mismatch_rules", "env", "kwargs"})


def parse_unit_deps(smap_text):
    if not isinstance(smap_text, str):
        return {}
    pat = re.compile(r"^\s*\d+\.\s+([^\s(]+)\s*\(.*?\bdeps:\s*([^)]*)\)", re.IGNORECASE | re.MULTILINE)
    out = {}
    for m in pat.finditer(smap_text):
        name = m.group(1)
        raw = m.group(2).strip()
        if raw.lower() in {"none", "無", "-"}:
            deps_list = []
        else:
            deps_list = [p.strip() for p in raw.split(",") if p.strip()]
        out[name] = deps_list
    return out


def transitive_ancestors(unit, deps):
    visited = set()
    stack = list(deps.get(unit, []))
    while stack:
        cur = stack.pop()
        if cur in visited or cur == unit:
            continue
        visited.add(cur)
        stack.extend(deps.get(cur, []))
    return sorted(visited)


def _upstream_produced(u, deps, unit_produced):
    agg = {}
    for anc in transitive_ancestors(u, deps):
        for field, keys in unit_produced.get(anc, {}).items():
            agg.setdefault(field, set()).update(keys)
    return {k: sorted(v) for k, v in agg.items()}


def _scan_field(entries, valid_up, valid_self):
    up_set = set(valid_up)
    self_set = set(valid_self)
    ghosts = {}
    self_added = set()
    for entry in entries:
        loc = entry.get("loc", "")
        for key in entry.get("keys", []):
            if key in up_set:
                continue
            if key in self_set:
                self_added.add(key)
                continue
            locs = ghosts.setdefault(key, [])
            if len(locs) < 5:
                locs.append(loc)
    return [ghosts, sorted(self_added)]


def _process_unit(u, deps, unit_produced, unit_consumed):
    ancestors = transitive_ancestors(u, deps)
    if not ancestors:
        return [[], []]
    up_prod = _upstream_produced(u, deps, unit_produced)
    self_prod = unit_produced.get(u, {})
    candidates = sorted((set(unit_consumed[u]) & set(up_prod)) - IGNORED_FIELDS)
    ghosts_out = []
    enriched_out = []
    for f in candidates:
        up_k = sorted(set(up_prod[f]))
        self_k = sorted(set(self_prod.get(f, [])))
        g, s = _scan_field(unit_consumed[u][f], up_k, self_k)
        if g:
            ghosts_out.append({"kind": "GHOST_INPUT_KEY", "downstream": u, "upstream": ancestors, "field": f, "ghost_keys": g, "allowed_keys": sorted(set(up_k) | set(self_k))})
        if s:
            enriched_out.append({"kind": "SELF_ENRICHED_SCHEMA", "unit": u, "field": f, "added_keys": s, "upstream_keys": up_k})
    return [ghosts_out, enriched_out]


def check_contract_drift(deps, unit_produced, unit_consumed):
    ghost_keys = []
    enriched = []
    for u in sorted(unit_consumed):
        g, e = _process_unit(u, deps, unit_produced, unit_consumed)
        ghost_keys.extend(g)
        enriched.extend(e)
    return {"ghost_keys": ghost_keys, "enriched": enriched}


def _engine_dead(canonical_values, producers, eng_set, sh_set):
    out = []
    for field, values in sorted(canonical_values.items()):
        for val in sorted(set(values)):
            if val not in eng_set:
                out.append({"kind": "ENGINE_DEAD_CLASSIFICATION", "field": field, "value": val, "producers": sorted(producers.get(field, {}).get(val, [])), "in_shell": val in sh_set})
    return out


def _one_sided(canonical_values: dict[str, list[str]], reader_roles: dict[str, list[str]], eng_set: set[str]) -> list[dict]:
    out = []
    for b in sorted(set(canonical_values.get("boundary", []))):
        roles = sorted(set(reader_roles.get(b, [])))
        if roles in (["declare"], ["read"]) and b not in eng_set:
            out.append({
                "kind": "ONE_SIDED_BOUNDARY",
                "boundary": b,
                "reader_roles_emitted": roles,
                "predicted_failure": "always unused_declaration" if roles == ["declare"] else "always missing_declaration",
            })
    return out


def check_classification_flow(canonical_values, producers, reader_roles, engine_literals, shell_literals):
    eng_set = set(engine_literals)
    sh_set = set(shell_literals)
    return {
        "engine_dead": _engine_dead(canonical_values, producers, eng_set, sh_set),
        "one_sided": _one_sided(canonical_values, reader_roles, eng_set),
    }


def _audit_tc(tc, has_undecided):
    files = sorted(set(tc.get("files", [])))
    lits = set(tc.get("literals", []))
    name = str(tc.get("name", ""))
    exts = (".sh", ".tf", ".go")
    mega = all([has_undecided, len(files) >= 4, any(f.endswith(exts) for f in files)])
    missing = all(["decide" in lits, "stale_decisions" not in lits])
    out = []
    if mega:
        out.append({"kind": "MEGA_FIXTURE_BLIND_SPOT_MASKING", "test": name, "written_files": files})
    if missing:
        out.append({"kind": "MISSING_STATE_TRANSITION_TEST", "test": name, "command": "decide"})
    return [out, sorted(lits)]


def audit_e2e_coverage(test_cases, defined_cmds, defined_verdicts):
    has_undecided = "undecided" in set(defined_verdicts)
    findings = []
    all_lits = set()
    names = []
    for tc in test_cases:
        out, lits = _audit_tc(tc, has_undecided)
        findings.extend(out)
        all_lits.update(lits)
        names.append(str(tc.get("name", "")))
    if len(test_cases) < 3:
        findings.append({"kind": "THIN_E2E_SUITE", "test_method_count": len(test_cases), "tests": names})
    untested_cmds = sorted(set(defined_cmds) - all_lits)
    if untested_cmds:
        findings.append({"kind": "UNTESTED_CLI_COMMANDS", "commands": untested_cmds})
    untested_verdicts = sorted(set(defined_verdicts) - all_lits)
    if untested_verdicts:
        findings.append({"kind": "UNTESTED_CLOSED_SET_VERDICTS", "verdicts": untested_verdicts})
    return findings


def format_audit_summary(contract_res, flow_res, e2e_findings, ast_findings):
    contract_ghosts = len(contract_res.get("ghost_keys", []))
    ast_ghosts = len(ast_findings)
    one_sided_boundaries = len(flow_res.get("one_sided", []))
    engine_dead_classes = len(flow_res.get("engine_dead", []))
    e2e_gaps = len(e2e_findings)
    ok = (contract_ghosts == 0) and (ast_ghosts == 0) and (one_sided_boundaries == 0) and (e2e_gaps == 0)
    status = "PASS" if ok else "FLAG"
    text = f"[{status}] Product Audit — contract_ghosts={contract_ghosts}, ast_ghosts={ast_ghosts}, one_sided_boundaries={one_sided_boundaries}, engine_dead_classes={engine_dead_classes}, e2e_gaps={e2e_gaps}"
    return {"ok": ok, "status": status, "counts": {"contract_ghosts": contract_ghosts, "ast_ghosts": ast_ghosts, "one_sided_boundaries": one_sided_boundaries, "engine_dead_classes": engine_dead_classes, "e2e_gaps": e2e_gaps}, "text": text}
