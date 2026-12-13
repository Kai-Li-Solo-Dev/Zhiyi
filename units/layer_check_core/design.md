## layer_check_core

### _check_syntax
- 拿到：source: str
- 交出：int | None（語法正確回傳 None，SyntaxError 回傳行號或 0）
- 要做的事：在 `try:` 內呼叫 `ast.parse(source)`；若拋出 `SyntaxError as exc`，用 dict-lookup `{None: 0}.get(exc.lineno, exc.lineno)` 避免 `or` 分支並回傳該整數；若無例外則回傳 `None`。
- 例子：_check_syntax("x = 1") -> None；_check_syntax("def (:") -> 1；_check_syntax("x = 1\ndef (:") -> 2。

### _build_records
- 拿到：rel_path: str, pairs: list[list], field: str
- 交出：list[dict]（每筆為 `{"file": rel_path, "line": line, field: val}`）
- 要做的事：令 `out = []`；對 `pairs` 的每個 `(line, val)` 依序 `out.append({"file": rel_path, "line": line, field: val})`；回傳 `out`。
- 例子：_build_records("guard/a.py", [[3, "zhiyi.cli"]], "target") -> [{"file": "guard/a.py", "line": 3, "target": "zhiyi.cli"}]；_build_records("b.py", [[5, "os.environ"]], "call") -> [{"file": "b.py", "line": 5, "call": "os.environ"}]；_build_records("a.py", [], "marker") -> []。

### _extract_layer
- 拿到：rel_path: str
- 交出：str
- 要做的事：令 `norm = rel_path.replace("\\", "/")`；若 `"/" in norm` 則回傳 `norm.split("/")[0]`；若 `norm.endswith(".py")` 則回傳 `norm[:-3]`；否則回傳 `norm`。
- 例子：_extract_layer("guard/check.py") -> "guard"；_extract_layer("guard\\check.py") -> "guard"；_extract_layer("config.py") -> "config"；_extract_layer("config") -> "config"。

### _is_high_import_path
- 拿到：name: str, pkg_names: list[str], high_layers: list[str]
- 交出：bool
- 要做的事：令 `parts = name.split(".")`；若 `len(parts) < 2` 則回傳 `False`；若 `parts[0] not in pkg_names` 則回傳 `False`；回傳 `parts[1] in high_layers`。
- 例子：_is_high_import_path("zhiyi.pipeline", ["zhiyi"], ["pipeline", "cli"]) -> True；_is_high_import_path("zhiyi.pipeline.run", ["zhiyi"], ["pipeline", "cli"]) -> True；_is_high_import_path("zhiyi.guard", ["zhiyi"], ["pipeline", "cli"]) -> False；_is_high_import_path("zhiyi", ["zhiyi"], ["pipeline", "cli"]) -> False；_is_high_import_path("os.path", ["zhiyi"], ["pipeline", "cli"]) -> False。

### _match_abs_from
- 拿到：module: str, names: list[str], pkg_names: list[str], high_layers: list[str]
- 交出：list[str]
- 要做的事：若 `_is_high_import_path(module, pkg_names, high_layers)` 則回傳 `[module]`；若 `"." in module` 則回傳 `[]`；若 `module not in pkg_names` 則回傳 `[]`；以 `matched = filter(set(high_layers).__contains__, names)` 篩選後回傳 `list(map(lambda n: f"{module}.{n}", matched))`。
- 例子：_match_abs_from("zhiyi.pipeline", ["run"], ["zhiyi"], ["pipeline", "cli"]) -> ["zhiyi.pipeline"]；_match_abs_from("zhiyi", ["pipeline", "guard", "cli"], ["zhiyi"], ["pipeline", "cli"]) -> ["zhiyi.pipeline", "zhiyi.cli"]；_match_abs_from("zhiyi.guard", ["pipeline"], ["zhiyi"], ["pipeline", "cli"]) -> []；_match_abs_from("os", ["path"], ["zhiyi"], ["pipeline", "cli"]) -> []。

### _match_rel_from
- 拿到：level: int, module: str, names: list[str], high_layers: list[str]
- 交出：list[str]
- 要做的事：令 `prefix = "." * level`；若 `not module` 則以 `matched = filter(set(high_layers).__contains__, names)` 篩選並回傳 `list(map(lambda n: prefix + n, matched))`；若 `set(module.split(".")).intersection(high_layers)` 為真則回傳 `[prefix + module]`；否則回傳 `[]`。
- 例子：_match_rel_from(2, "pipeline", ["run"], ["pipeline", "cli"]) -> ["..pipeline"]；_match_rel_from(2, "sub.cli", ["main"], ["pipeline", "cli"]) -> ["..sub.cli"]；_match_rel_from(2, "", ["pipeline", "guard"], ["pipeline", "cli"]) -> ["..pipeline"]；_match_rel_from(1, "guard", ["x"], ["pipeline", "cli"]) -> []。

### _match_import_entry
- 拿到：entry: dict（鍵為 kind、line、level、module、names）, pkg_names: list[str], high_layers: list[str]
- 交出：list[str]
- 要做的事：若 `entry["kind"] == "import"` 則回傳 `list(filter(lambda n: _is_high_import_path(n, pkg_names, high_layers), entry["names"]))`；若 `entry["level"] > 0` 則回傳 `_match_rel_from(entry["level"], entry["module"], entry["names"], high_layers)`；否則回傳 `_match_abs_from(entry["module"], entry["names"], pkg_names, high_layers)`。
- 例子：_match_import_entry({"kind": "import", "line": 1, "level": 0, "module": "", "names": ["zhiyi.pipeline"]}, ["zhiyi"], ["pipeline", "cli"]) -> ["zhiyi.pipeline"]；_match_import_entry({"kind": "from", "line": 2, "level": 1, "module": "cli", "names": ["app"]}, ["zhiyi"], ["pipeline", "cli"]) -> [".cli"]；_match_import_entry({"kind": "from", "line": 3, "level": 0, "module": "zhiyi", "names": ["pipeline"]}, ["zhiyi"], ["pipeline", "cli"]) -> ["zhiyi.pipeline"]。

### _parse_imports
- 拿到：source: str（合法 Python 原始碼）
- 交出：list[dict]（每筆含 kind、line、level、module、names，並以 `(line, kind, module, names)` 排序）
- 要做的事：令 `items = []`；對 `ast.walk(ast.parse(source))` 的每個 `node`：若 `isinstance(node, ast.Import)` 則加入 `{"kind": "import", "line": node.lineno, "level": 0, "module": "", "names": list(map(lambda a: a.name, node.names))}`；否則若 `isinstance(node, ast.ImportFrom)` 則以 `mod = {None: ""}.get(node.module, node.module)` 並加入 `{"kind": "from", "line": node.lineno, "level": node.level, "module": mod, "names": list(map(lambda a: a.name, node.names))}`。最後執行 `items.sort(key=lambda x: (x["line"], x["kind"], x["module"], x["names"]))` 並回傳 `items`。
- 例子：_parse_imports("import os\nfrom zhiyi import pipeline") -> [{"kind": "import", "line": 1, "level": 0, "module": "", "names": ["os"]}, {"kind": "from", "line": 2, "level": 0, "module": "zhiyi", "names": ["pipeline"]}]；_parse_imports("x = 1") -> []。

### _parse_dynamic_imports
- 拿到：source: str（合法 Python 原始碼）
- 交出：list[dict]（每筆為 `{"kind": "import", "line": int, "level": 0, "module": "", "names": [str]}`，依 `(line, names)` 排序）
- 要做的事：令 `targets = ("importlib.import_module", "import_module", "__import__")`、`items = []`；對 `ast.walk(ast.parse(source))` 的每個 `node`：若 `not isinstance(node, ast.Call)` 則 `continue`；若 `ast.unparse(node.func) not in targets` 則 `continue`；令 `val = getattr((node.args + [None])[0], "value", None)`；若 `isinstance(val, str)` 則加入 `{"kind": "import", "line": node.lineno, "level": 0, "module": "", "names": [val]}`。最後執行 `items.sort(key=lambda x: (x["line"], x["names"]))` 並回傳 `items`。
- 例子：_parse_dynamic_imports('importlib.import_module("zhiyi.pipeline.keypoints")') -> [{"kind": "import", "line": 1, "level": 0, "module": "", "names": ["zhiyi.pipeline.keypoints"]}]；_parse_dynamic_imports('__import__("zhiyi.pipeline")
import_module(mod_name)') -> [{"kind": "import", "line": 1, "level": 0, "module": "", "names": ["zhiyi.pipeline"]}]。

### check_import_layering
- 拿到：rel_path: str, source: str, low_layers: list[str], high_layers: list[str], pkg_names: list[str]
- 交出：list[dict]（每筆為 `{"file": rel_path, "line": int, "target": str}`，依 `(line, target)` 去重排序）
- 要做的事：若 `_extract_layer(rel_path) not in low_layers` 則回傳 `[]`；呼叫 `err = _check_syntax(source)`，若 `err is not None` 則回傳 `[{"file": rel_path, "line": err, "target": "syntax_error"}]`；令 `seen = set()`，對 `_parse_imports(source) + _parse_dynamic_imports(source)` 的每個 `entry` 再對 `_match_import_entry(entry, pkg_names, high_layers)` 的每個 `target` 執行 `seen.add((entry["line"], target))`；最後回傳 `_build_records(rel_path, sorted(seen), "target")`。
- 例子：check_import_layering("guard/a.py", "from zhiyi import pipeline", ["guard", "config"], ["pipeline", "cli"], ["zhiyi"]) -> [{"file": "guard/a.py", "line": 1, "target": "zhiyi.pipeline"}]；check_import_layering("guard/a.py", 'importlib.import_module("zhiyi.pipeline.keypoints")', ["guard", "config"], ["pipeline", "cli"], ["zhiyi"]) -> [{"file": "guard/a.py", "line": 1, "target": "zhiyi.pipeline.keypoints"}]；check_import_layering("config.py", "import zhiyi.cli", ["guard", "config"], ["pipeline", "cli"], ["zhiyi"]) -> [{"file": "config.py", "line": 1, "target": "zhiyi.cli"}]；check_import_layering("pipeline/a.py", "import zhiyi.cli", ["guard", "config"], ["pipeline", "cli"], ["zhiyi"]) -> []；check_import_layering("guard/a.py", "def (:", ["guard"], ["pipeline"], ["zhiyi"]) -> [{"file": "guard/a.py", "line": 1, "target": "syntax_error"}]。

### _extract_string_literals
- 拿到：source: str（合法 Python 原始碼）
- 交出：list[dict]（每筆為 `{"line": int, "value": str}`，依 `(line, value)` 排序）
- 要做的事：令 `literals = []`；對 `ast.walk(ast.parse(source))` 的每個 `node`，若 `isinstance(node, ast.Constant)` 且在內層判斷 `isinstance(node.value, str)` 則加入 `{"line": node.lineno, "value": node.value}`；最後執行 `literals.sort(key=lambda x: (x["line"], x["value"]))` 並回傳 `literals`。
- 例子：_extract_string_literals('"""doc"""\nx = "hi"\ny = 42') -> [{"line": 1, "value": "doc"}, {"line": 2, "value": "hi"}]；_extract_string_literals("# comment only\nx = 1") -> []。

### check_personal_paths
- 拿到：rel_path: str, source: str, forbidden_markers: list[str]
- 交出：list[dict]（每筆為 `{"file": rel_path, "line": int, "marker": str}`，依 `(line, marker)` 去重排序）
- 要做的事：呼叫 `err = _check_syntax(source)`，若 `err is not None` 則回傳 `[{"file": rel_path, "line": err, "marker": "syntax_error"}]`；令 `markers = list(filter(None, forbidden_markers))`、`seen = set()`；對 `_extract_string_literals(source)` 的每個 `item`，再對 `markers` 的每個 `marker`，若 `marker in item["value"]` 則 `seen.add((item["line"], marker))`；最後回傳 `_build_records(rel_path, sorted(seen), "marker")`。
- 例子：check_personal_paths("a.py", 'P = "/Users/bob/x"', ["/Users/"]) -> [{"file": "a.py", "line": 1, "marker": "/Users/"}]；check_personal_paths("a.py", '# /Users/bob/x\nP = "ok"', ["/Users/"]) -> []；check_personal_paths("a.py", '"""/Users/bob"""', ["/Users/"]) -> [{"file": "a.py", "line": 1, "marker": "/Users/"}]；check_personal_paths("a.py", "def (:", ["/Users/"]) -> [{"file": "a.py", "line": 1, "marker": "syntax_error"}]。

### _match_config_call
- 拿到：expr: str, config_calls: list[str]
- 交出：str（命中回傳規則字串，否則回傳 `""`）
- 要做的事：令 `parts = expr.split(".")`；若 `parts[0] in ("None", "True", "False")` 則回傳 `""`；若 `not all(map(str.isidentifier, parts))` 則回傳 `""`；若 `expr in config_calls` 則回傳 `expr`；若 `parts[-1] in config_calls` 則回傳 `parts[-1]`；否則回傳 `""`。
- 例子：_match_config_call("os.environ.get", ["os.environ.get"]) -> "os.environ.get"；_match_config_call("zhiyi_config.get_slot", ["get_slot"]) -> "get_slot"；_match_config_call("d.get", ["os.environ.get"]) -> ""；_match_config_call("get_cfg().get_slot", ["get_slot"]) -> ""；_match_config_call("", ["get_slot"]) -> ""。

### _collect_top_level_calls
- 拿到：source: str（合法 Python 原始碼）
- 交出：list[dict]（每筆為 `{"line": int, "expr": str}`，依 `(line, expr)` 排序）
- 要做的事：令 `stack = list(ast.parse(source).body)`、`calls = []`；在 `while stack:` 迴圈內取出 `node = stack.pop()`：若 `isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))` 則 `continue`；若 `ast.unparse(node).startswith("if __name__ == '__main__':\n")` 則 `continue`；若 `isinstance(node, ast.Call)` 則 `calls.append({"line": node.lineno, "expr": ast.unparse(node.func)})`；接著 `stack.extend(ast.iter_child_nodes(node))`。迴圈結束後 `calls.sort(key=lambda x: (x["line"], x["expr"]))` 並回傳 `calls`。
- 例子：_collect_top_level_calls("X = os.environ.get('A')\ndef f():\n    os.environ.get('B')") -> [{"line": 1, "expr": "os.environ.get"}]；_collect_top_level_calls("if __name__ == '__main__':\n    os.environ.get('A')") -> []。

### _collect_top_level_subscripts
- 拿到：source: str（合法 Python 原始碼）
- 交出：list[dict]（每筆為 `{"line": int, "expr": str}`，依 `(line, expr)` 排序）
- 要做的事：令 `stack = list(ast.parse(source).body)`、`subs = []`；在 `while stack:` 迴圈內取出 `node = stack.pop()`：若 `isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))` 則 `continue`；若 `ast.unparse(node).startswith("if __name__ == '__main__':\n")` 則 `continue`；若 `isinstance(node, ast.Subscript)` 則 `subs.append({"line": node.lineno, "expr": ast.unparse(node.value)})`；接著 `stack.extend(ast.iter_child_nodes(node))`。迴圈結束後 `subs.sort(key=lambda x: (x["line"], x["expr"]))` 並回傳 `subs`。
- 例子：_collect_top_level_subscripts("X = os.environ['A']\ndef f():\n    return os.environ['B']") -> [{"line": 1, "expr": "os.environ"}]；_collect_top_level_subscripts("if __name__ == '__main__':\n    x = os.environ['A']") -> []。

### check_module_level_config_reads
- 拿到：rel_path: str, source: str, config_calls: list[str]
- 交出：list[dict]（每筆為 `{"file": rel_path, "line": int, "call": str}`，依 `(line, call)` 去重排序）
- 要做的事：呼叫 `err = _check_syntax(source)`，若 `err is not None` 則回傳 `[{"file": rel_path, "line": err, "call": "syntax_error"}]`；令 `seen = set()`；對 `_collect_top_level_calls(source)` 的每個 `item`，呼叫 `matched = _match_config_call(item["expr"], config_calls)`，若 `matched` 非空則 `seen.add((item["line"], matched))`；若 `"os.environ" in config_calls`，則對 `filter(lambda x: x["expr"] == "os.environ", _collect_top_level_subscripts(source))` 以 `seen.update(map(lambda x: (x["line"], "os.environ"), env_subs))` 加入下標命中；最後回傳 `_build_records(rel_path, sorted(seen), "call")`。
- 例子：check_module_level_config_reads("a.py", "X = os.environ.get('K')", ["os.environ.get"]) -> [{"file": "a.py", "line": 1, "call": "os.environ.get"}]；check_module_level_config_reads("a.py", "X = os.environ['K']", ["os.environ"]) -> [{"file": "a.py", "line": 1, "call": "os.environ"}]；check_module_level_config_reads("a.py", "if __name__ == '__main__':\n    os.environ.get('K')", ["os.environ.get"]) -> []；check_module_level_config_reads("a.py", "def (:", ["os.environ.get"]) -> [{"file": "a.py", "line": 1, "call": "syntax_error"}]。

### _format_hit_lines
- 拿到：hits: list[dict], tag: str, field: str
- 交出：list[str]
- 要做的事：令 `lines = []`；對 `hits` 的每個 `h`，執行 `lines.append(f"  [{tag}] {h['file']}:{h['line']} -> {h[field]}")`；回傳 `lines`。
- 例子：_format_hit_lines([{"file": "guard/a.py", "line": 2, "target": "zhiyi.cli"}], "layer", "target") -> ["  [layer] guard/a.py:2 -> zhiyi.cli"]；_format_hit_lines([], "path", "marker") -> []。

### format_layer_violations
- 拿到：layer_hits: list[dict], path_hits: list[dict], config_hits: list[dict]
- 交出：dict（鍵為 passed: bool、total: int、summary: str）
- 要做的事：令 `total = len(layer_hits) + len(path_hits) + len(config_hits)`；若 `total == 0` 則回傳 `{"passed": True, "total": 0, "summary": "PASS: 0 layering/path/config violations"}`；否則令 `header = f"FAIL: {total} violation(s) (layer={len(layer_hits)}, personal_path={len(path_hits)}, import_config={len(config_hits)})"`；依序串接 `_format_hit_lines(layer_hits, "layer", "target") + _format_hit_lines(path_hits, "path", "marker") + _format_hit_lines(config_hits, "config", "call")` 為 `details`；令 `lines = [header] + details[:10]`；若 `total > 10` 則 `lines.append(f"  ... (+{total - 10} more)")`；回傳 `{"passed": False, "total": total, "summary": "\n".join(lines)}`。
- 例子：format_layer_violations([], [], []) -> {"passed": True, "total": 0, "summary": "PASS: 0 layering/path/config violations"}；format_layer_violations([{"file": "guard/a.py", "line": 1, "target": "zhiyi.cli"}], [], []) -> {"passed": False, "total": 1, "summary": "FAIL: 1 violation(s) (layer=1, personal_path=0, import_config=0)\n  [layer] guard/a.py:1 -> zhiyi.cli"}。

## Requirement Coverage
- 1: check_import_layering, _check_syntax, _build_records, _extract_layer, _is_high_import_path, _match_abs_from, _match_rel_from, _match_import_entry, _parse_imports, _parse_dynamic_imports
- 2: check_personal_paths, _check_syntax, _build_records, _extract_string_literals
- 3: check_module_level_config_reads, _check_syntax, _build_records, _match_config_call, _collect_top_level_calls, _collect_top_level_subscripts
- 4: format_layer_violations, _format_hit_lines
