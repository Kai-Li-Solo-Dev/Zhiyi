"""Thin I/O shell for product-level cross-unit contract, classification flow, and E2E auditing."""
from __future__ import annotations

import ast
import json
import re
from collections import defaultdict
from pathlib import Path

from zhiyi.pipeline import product_audit_core as core


def _extract_named_dicts(obj, parent_key: str | None, out: dict[str, list[set[str]]]):
    if isinstance(obj, dict):
        _extract_from_dict(obj, parent_key, out)
    elif isinstance(obj, list):
        _extract_from_items(obj, f"{parent_key}[]" if parent_key else None, out)


def _extract_from_items(items: list, key: str | None, out: dict[str, list[set[str]]]):
    for item in items:
        if isinstance(item, dict):
            _extract_named_dicts(item, key, out)


def _extract_from_dict(obj: dict, parent_key: str | None, out: dict[str, list[set[str]]]):
    if "丟出" in obj and set(obj.keys()) <= {"丟出", "訊息"}:
        return
    if parent_key:
        out[parent_key].append(set(obj.keys()))
    for k, v in obj.items():
        if isinstance(v, dict):
            _extract_named_dicts(v, k, out)
        elif isinstance(v, list):
            _extract_from_items(v, f"{k}[]", out)


def _collect_field_values(obj, out: dict[str, set[str]], boundary_roles: dict[str, set[str]]):
    if isinstance(obj, dict):
        if "丟出" in obj and set(obj.keys()) <= {"丟出", "訊息"}:
            return
        for f in ("boundary", "role", "status"):
            val = obj.get(f)
            if isinstance(val, str) and val.strip():
                out[f].add(val.strip())
        if isinstance(obj.get("boundary"), str) and isinstance(obj.get("role"), str):
            boundary_roles[obj["boundary"].strip()].add(obj["role"].strip())
        for v in obj.values():
            _collect_field_values(v, out, boundary_roles)
    elif isinstance(obj, list):
        for item in obj:
            _collect_field_values(item, out, boundary_roles)


def _extract_string_literals(py_file: Path) -> set[str]:
    if not py_file.is_file():
        return set()
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    except SyntaxError:
        return set()
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def _extract_const_set(py_file: Path, name_substr: str) -> set[str]:
    if not py_file.is_file():
        return set()
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
    except SyntaxError:
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and name_substr in t.id.upper():
                    for sub in ast.walk(node.value):
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                            found.add(sub.value)
    return found


_PRODUCT_SUFFIXES = ("decision", "fact", "verdict", "undecided", "coverage", "provenance")
_UNREADABLE = object()


def _load_cases_file(cp: Path):
    try:
        return json.loads(cp.read_text(encoding="utf-8"))
    except Exception:
        return _UNREADABLE


def _record_case_output(exp, fn_name: str, prod_raw, vals, b_roles):
    if isinstance(exp, dict) and "丟出" not in exp:
        for suffix in _PRODUCT_SUFFIXES:
            if suffix in fn_name.lower():
                prod_raw[suffix].append(set(exp.keys()))
    _extract_named_dicts(exp, None, prod_raw)
    _collect_field_values(exp, vals, b_roles)


def _case_input_keysets(args) -> dict[str, list[set[str]]]:
    tmp_in: dict[str, list[set[str]]] = defaultdict(list)
    if isinstance(args, list):
        for a in args:
            _extract_named_dicts(a, None, tmp_in)
    elif isinstance(args, dict):
        for k, v in args.items():
            _extract_named_dicts(v, k, tmp_in)
    return tmp_in


def _record_case_input(args, loc: str, cons_raw):
    for field, keysets in _case_input_keysets(args).items():
        for ks in keysets:
            cons_raw[field].append({"loc": loc, "keys": sorted(ks)})


def _scan_one_unit(unit_dir: Path):
    prod_raw: dict[str, list[set[str]]] = defaultdict(list)
    cons_raw: dict[str, list[dict]] = defaultdict(list)
    vals: dict[str, set[str]] = defaultdict(set)
    b_roles: dict[str, set[str]] = defaultdict(set)
    for cp in sorted(unit_dir.glob("cases_*.json")):
        data = _load_cases_file(cp)
        if data is _UNREADABLE:
            continue
        fn_name = data.get("函式") or cp.stem.removeprefix("cases_")
        for idx, case in enumerate(data.get("題") or [], 1):
            if not isinstance(case, dict):
                continue
            _record_case_output(case.get("預期"), fn_name, prod_raw, vals, b_roles)
            _record_case_input(case.get("參數"), f"{cp.name}#{idx}", cons_raw)
    return prod_raw, cons_raw, vals, b_roles


def _scan_unit_cases(repo_dir: Path, unit_names: list[str]):
    units_dir = repo_dir / "units"
    unit_produced: dict[str, dict[str, list[str]]] = {}
    unit_consumed: dict[str, dict[str, list[dict]]] = {}
    producers: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    reader_roles: dict[str, set[str]] = defaultdict(set)

    for u in unit_names:
        prod_raw, cons_raw, vals, b_roles = _scan_one_unit(units_dir / u)
        unit_produced[u] = {f: sorted(set().union(*kss)) for f, kss in prod_raw.items() if kss}
        unit_consumed[u] = dict(cons_raw)
        for f, vs in vals.items():
            for v in vs:
                producers[f][v].add(u)
        if u.startswith("reader_"):
            for b, rs in b_roles.items():
                reader_roles[b] |= rs

    return unit_produced, unit_consumed, producers, reader_roles


def _allowed_fields(u: str, ancestors, unit_produced: dict[str, dict[str, list[str]]]) -> dict[str, tuple[list[str], set[str]]]:
    allowed: dict[str, tuple[list[str], set[str]]] = {}
    for anc in sorted(ancestors):
        for field, ks in unit_produced.get(anc, {}).items():
            if not ks:
                continue
            srcs, uks = allowed.get(field, ([], set()))
            if anc not in srcs:
                srcs.append(anc)
            uks.update(ks)
            allowed[field] = (srcs, uks)
    for field, ks in unit_produced.get(u, {}).items():
        if field in allowed:
            allowed[field][1].update(ks)
    return allowed


def _str_const(node) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _is_get_call(node) -> bool:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"


def _assigned_key(val) -> str | None:
    """`x = <expr>.get("k")` or `x = <expr>["k"]` -> "k"."""
    if _is_get_call(val) and val.args:
        return _str_const(val.args[0])
    if isinstance(val, ast.Subscript):
        return _str_const(val.slice)
    return None


def _var_to_field(fn, allowed) -> dict[str, str]:
    var_to_field: dict[str, str] = {}
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            key = _assigned_key(node.value)
            if key and key in allowed:
                var_to_field[node.targets[0].id] = key
    return var_to_field


def _key_access(node) -> tuple[str | None, str | None]:
    """`name.get("k")` or `name["k"]` -> ("name", "k")."""
    if _is_get_call(node):
        if isinstance(node.func.value, ast.Name) and node.args and _str_const(node.args[0]) is not None:
            return node.func.value.id, node.args[0].value
    elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and _str_const(node.slice) is not None:
        return node.value.id, node.slice.value
    return None, None


def _fn_ghosts(fn, file_name: str, allowed) -> list[dict]:
    var_to_field = _var_to_field(fn, allowed)
    found: list[dict] = []
    for node in ast.walk(fn):
        av, ak = _key_access(node)
        if not (av in var_to_field and ak):
            continue
        field = var_to_field[av]
        srcs, valid = allowed[field]
        if valid and ak not in valid:
            found.append({
                "kind": "AST_GHOST_KEY_ACCESS",
                "file": file_name,
                "function": fn.name,
                "line": node.lineno,
                "field": field,
                "accessed_key": ak,
                "upstream": srcs,
                "allowed_keys": sorted(valid),
            })
    return found


def _parse_py(py_file: Path):
    try:
        return ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    except SyntaxError:
        return None


def _scan_ast_ghosts(repo_dir: Path, unit_names: list[str], deps: dict[str, list[str]], unit_produced: dict[str, dict[str, list[str]]]) -> list[dict]:
    ast_findings: list[dict] = []
    for u in unit_names:
        py_file = repo_dir / f"{u}.py"
        if not py_file.is_file():
            continue
        ancestors = core.transitive_ancestors(u, deps)
        if not ancestors:
            continue
        allowed = _allowed_fields(u, ancestors, unit_produced)
        tree = _parse_py(py_file)
        if tree is None:
            continue
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            ast_findings.extend(_fn_ghosts(fn, py_file.name, allowed))
    return ast_findings


def _looks_like_rel_path(s: str) -> bool:
    if "\n" in s or " " in s or len(s) > 80:
        return False
    return any(s.endswith(ext) for ext in (".py", ".ts", ".js", ".rs", ".yml", ".yaml", ".sh", ".env", ".example", ".toml", ".tf", ".go")) or s == "Dockerfile"


def _scan_e2e_tests(repo_dir: Path, smap_text: str):
    tests_dir = repo_dir / "tests"
    test_cases: list[dict] = []
    if tests_dir.is_dir():
        for tf in sorted(tests_dir.glob("test_*.py")):
            try:
                tree = ast.parse(tf.read_text(encoding="utf-8"), filename=str(tf))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    lits = sorted({n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)})
                    files = sorted(s for s in lits if _looks_like_rel_path(s))
                    test_cases.append({"name": f"{tf.name}::{node.name}", "files": files, "literals": lits})

    defined_cmds: list[str] = []
    m = re.search(r"`[a-zA-Z0-9_-]+\s+([a-z0-9_-]+(?:\|[a-z0-9_-]+)+)", smap_text)
    if m:
        defined_cmds = [c.strip() for c in m.group(1).split("|") if c.strip()]
    defined_verdicts = sorted(_extract_const_set(repo_dir / "model.py", "VERDICT"))
    return test_cases, defined_cmds, defined_verdicts


def run_product_audit(repo_path: str) -> dict:
    repo_dir = Path(repo_path).expanduser().resolve()
    smap_p = repo_dir / "structure_map.md"
    smap_text = smap_p.read_text(encoding="utf-8") if smap_p.is_file() else ""
    deps = core.parse_unit_deps(smap_text)

    units_dir = repo_dir / "units"
    unit_names = sorted(d.name for d in units_dir.iterdir() if d.is_dir()) if units_dir.is_dir() else []

    unit_produced, unit_consumed, producers, reader_roles = _scan_unit_cases(repo_dir, unit_names)
    contract_res = core.check_contract_drift(deps, unit_produced, unit_consumed)
    ast_findings = _scan_ast_ghosts(repo_dir, unit_names, deps, unit_produced)

    canon_b = sorted(_extract_const_set(repo_dir / "rules_default.py", "BOUNDAR"))
    canon_s = sorted(_extract_const_set(repo_dir / "model.py", "STATUS"))
    canonical_values: dict[str, list[str]] = {}
    if canon_b:
        canonical_values["boundary"] = canon_b
        for b in canon_b:
            producers["boundary"][b].add("rules_default")
    if canon_s:
        canonical_values["status"] = canon_s
        for s in canon_s:
            producers["status"][s].add("model")

    engine_lits: set[str] = set()
    shell_lits: set[str] = set()
    for u in unit_names:
        if u.startswith("core_"):
            engine_lits |= _extract_string_literals(repo_dir / f"{u}.py")
        elif u in ("cli", "store"):
            shell_lits |= _extract_string_literals(repo_dir / f"{u}.py")

    prod_lists = {f: {v: sorted(us) for v, us in vm.items()} for f, vm in producers.items()}
    rr_lists = {b: sorted(rs) for b, rs in reader_roles.items()}
    flow_res = core.check_classification_flow(canonical_values, prod_lists, rr_lists, sorted(engine_lits), sorted(shell_lits))

    test_cases, defined_cmds, defined_verdicts = _scan_e2e_tests(repo_dir, smap_text)
    e2e_findings = core.audit_e2e_coverage(test_cases, defined_cmds, defined_verdicts)

    summary = core.format_audit_summary(contract_res, flow_res, e2e_findings, ast_findings)
    return {
        "repo": str(repo_dir),
        "summary": summary,
        "contracts": contract_res,
        "ast_ghosts": ast_findings,
        "classification_flow": flow_res,
        "e2e_audit": e2e_findings,
    }
