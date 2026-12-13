from __future__ import annotations

import ast


def _check_syntax(source: str) -> int | None:
    try:
        ast.parse(source)
    except SyntaxError as exc:
        return {None: 0}.get(exc.lineno, exc.lineno)
    return None


def _build_records(rel_path: str, pairs: list[list], field: str) -> list[dict]:
    out: list[dict] = []
    for line, val in pairs:
        out.append({"file": rel_path, "line": line, field: val})
    return out


def _extract_layer(rel_path: str) -> str:
    norm = rel_path.replace("\\", "/")
    if "/" in norm:
        return norm.split("/")[0]
    if norm.endswith(".py"):
        return norm[:-3]
    return norm


def _is_high_import_path(
    name: str,
    pkg_names: list[str],
    high_layers: list[str],
) -> bool:
    parts = name.split(".")
    if len(parts) < 2:
        return False
    if parts[0] not in pkg_names:
        return False
    return parts[1] in high_layers


def _match_abs_from(
    module: str,
    names: list[str],
    pkg_names: list[str],
    high_layers: list[str],
) -> list[str]:
    if _is_high_import_path(module, pkg_names, high_layers):
        return [module]
    if "." in module:
        return []
    if module not in pkg_names:
        return []
    matched = filter(set(high_layers).__contains__, names)
    return [f"{module}.{n}" for n in matched]


def _match_rel_from(
    level: int,
    module: str,
    names: list[str],
    high_layers: list[str],
) -> list[str]:
    prefix = "." * level
    if not module:
        matched = filter(set(high_layers).__contains__, names)
        return [prefix + n for n in matched]
    if set(module.split(".")).intersection(high_layers):
        return [prefix + module]
    return []


def _match_import_entry(
    entry: dict,
    pkg_names: list[str],
    high_layers: list[str],
) -> list[str]:
    if entry["kind"] == "import":
        return list(
            filter(
                lambda n: _is_high_import_path(n, pkg_names, high_layers),
                entry["names"],
            )
        )
    if entry["level"] > 0:
        return _match_rel_from(
            entry["level"],
            entry["module"],
            entry["names"],
            high_layers,
        )
    return _match_abs_from(
        entry["module"],
        entry["names"],
        pkg_names,
        high_layers,
    )


def _parse_imports(source: str) -> list[dict]:
    items: list[dict] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        is_from = isinstance(node, ast.ImportFrom)
        raw_mod = getattr(node, "module", "")
        mod = {None: ""}.get(raw_mod, raw_mod)
        items.append({
            "kind": {True: "from", False: "import"}[is_from],
            "line": node.lineno,
            "level": getattr(node, "level", 0),
            "module": mod,
            "names": [a.name for a in node.names],
        })
    items.sort(key=lambda x: (x["line"], x["kind"], x["module"], x["names"]))
    return items


def _parse_dynamic_imports(source: str) -> list[dict]:
    targets = ("importlib.import_module", "import_module", "__import__")
    items: list[dict] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        if ast.unparse(node.func) not in targets:
            continue
        val = getattr((node.args + [None])[0], "value", None)
        if isinstance(val, str):
            items.append({
                "kind": "import",
                "line": node.lineno,
                "level": 0,
                "module": "",
                "names": [val],
            })
    items.sort(key=lambda x: (x["line"], x["names"]))
    return items


def check_import_layering(
    rel_path: str,
    source: str,
    low_layers: list[str],
    high_layers: list[str],
    pkg_names: list[str],
) -> list[dict]:
    if _extract_layer(rel_path) not in low_layers:
        return []
    err = _check_syntax(source)
    if err is not None:
        return [{"file": rel_path, "line": err, "target": "syntax_error"}]
    seen: set[tuple[int, str]] = set()
    entries = _parse_imports(source) + _parse_dynamic_imports(source)
    for entry in entries:
        for target in _match_import_entry(entry, pkg_names, high_layers):
            seen.add((entry["line"], target))
    return _build_records(rel_path, sorted(seen), "target")


def _extract_string_literals(source: str) -> list[dict]:
    literals: list[dict] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            literals.append({"line": node.lineno, "value": node.value})
    literals.sort(key=lambda x: (x["line"], x["value"]))
    return literals


def check_personal_paths(
    rel_path: str,
    source: str,
    forbidden_markers: list[str],
) -> list[dict]:
    err = _check_syntax(source)
    if err is not None:
        return [{"file": rel_path, "line": err, "marker": "syntax_error"}]
    markers = list(filter(None, forbidden_markers))
    seen: set[tuple[int, str]] = set()
    for item in _extract_string_literals(source):
        for marker in markers:
            if marker in item["value"]:
                seen.add((item["line"], marker))
    return _build_records(rel_path, sorted(seen), "marker")


def _match_config_call(expr: str, config_calls: list[str]) -> str:
    parts = expr.split(".")
    if parts[0] in ("None", "True", "False"):
        return ""
    if not all(map(str.isidentifier, parts)):
        return ""
    if expr in config_calls:
        return expr
    if parts[-1] in config_calls:
        return parts[-1]
    return ""


def _collect_top_level_calls(source: str) -> list[dict]:
    stack = list(ast.parse(source).body)
    calls: list[dict] = []
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if ast.unparse(node).startswith("if __name__ == '__main__':\n"):
            continue
        if isinstance(node, ast.Call):
            calls.append({"line": node.lineno, "expr": ast.unparse(node.func)})
        stack.extend(ast.iter_child_nodes(node))
    calls.sort(key=lambda x: (x["line"], x["expr"]))
    return calls


def _collect_top_level_subscripts(source: str) -> list[dict]:
    stack = list(ast.parse(source).body)
    subs: list[dict] = []
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if ast.unparse(node).startswith("if __name__ == '__main__':\n"):
            continue
        if isinstance(node, ast.Subscript):
            subs.append({"line": node.lineno, "expr": ast.unparse(node.value)})
        stack.extend(ast.iter_child_nodes(node))
    subs.sort(key=lambda x: (x["line"], x["expr"]))
    return subs


def check_module_level_config_reads(
    rel_path: str,
    source: str,
    config_calls: list[str],
) -> list[dict]:
    err = _check_syntax(source)
    if err is not None:
        return [{"file": rel_path, "line": err, "call": "syntax_error"}]
    seen: set[tuple[int, str]] = set()
    for item in _collect_top_level_calls(source):
        matched = _match_config_call(item["expr"], config_calls)
        if matched:
            seen.add((item["line"], matched))
    if "os.environ" in config_calls:
        env_subs = filter(
            lambda x: x["expr"] == "os.environ",
            _collect_top_level_subscripts(source),
        )
        seen.update((x["line"], "os.environ") for x in env_subs)
    return _build_records(rel_path, sorted(seen), "call")


def _format_hit_lines(hits: list[dict], tag: str, field: str) -> list[str]:
    lines: list[str] = []
    for h in hits:
        lines.append(f"  [{tag}] {h['file']}:{h['line']} -> {h[field]}")
    return lines


def format_layer_violations(
    layer_hits: list[dict], path_hits: list[dict], config_hits: list[dict]
) -> dict:
    total = len(layer_hits) + len(path_hits) + len(config_hits)
    if total == 0:
        msg = "PASS: 0 layering/path/config violations"
        return {"passed": True, "total": 0, "summary": msg}
    counts = (
        f"layer={len(layer_hits)}, personal_path={len(path_hits)}, "
        f"import_config={len(config_hits)}"
    )
    header = f"FAIL: {total} violation(s) ({counts})"
    details = (
        _format_hit_lines(layer_hits, "layer", "target")
        + _format_hit_lines(path_hits, "path", "marker")
        + _format_hit_lines(config_hits, "config", "call")
    )
    lines = [header] + details[:10]
    if total > 10:
        lines.append(f"  ... (+{total - 10} more)")
    return {"passed": False, "total": total, "summary": "\n".join(lines)}
