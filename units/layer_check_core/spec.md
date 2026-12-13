# layer_check_core Specification

## Goal
Small, pure, zero-I/O static hygiene checker for Zhiyi (#126). Enforces architectural layering (`guard`/`metrics`/`sandbox`/`config` must not import `pipeline`/`cli`), detects machine-specific personal path literals, detects top-level import-time config/env reads, and formats a concise summary for CI and tests.

## Requirements

1. **Check import layering (`check_import_layering`)**:
   - Signature: `check_import_layering(rel_path: str, source: str, low_layers: list[str], high_layers: list[str], pkg_names: list[str]) -> list[dict]`.
   - Normalize `rel_path` separators (`\` -> `/`). Determine `layer`:
     - If `"/"` in normalized `rel_path`, `layer` is the first path segment (`parts[0]`).
     - Otherwise (top-level module such as `"config.py"`), `layer` is the filename stem (strip trailing `".py"` if present).
   - If `layer` is not in `low_layers`, return `[]`.
   - Parse `source` with `ast.parse`. If `SyntaxError`, return `[{"file": rel_path, "line": exc.lineno or 0, "target": "syntax_error"}]`.
   - Walk all `ast.Import` and `ast.ImportFrom` nodes anywhere in the AST (including inside functions):
     - For `ast.Import`: for each alias, split `alias.name` on `"."`. If `len(parts) >= 2` and `parts[0]` in `pkg_names` and `parts[1]` in `high_layers`, record `{"file": rel_path, "line": node.lineno, "target": alias.name}`.
     - For `ast.ImportFrom`: split `node.module or ""` on `"."`.
       - If `node.level == 0`:
         - If `len(parts) >= 2` and `parts[0]` in `pkg_names` and `parts[1]` in `high_layers`: record target `node.module`.
         - Else if `len(parts) == 1` and `parts[0]` in `pkg_names`: for each alias in `node.names`, if `alias.name` in `high_layers`, record target `f"{parts[0]}.{alias.name}"`.
       - If `node.level > 0`:
         - Prefix is `"." * node.level`.
         - If `node.module` is non-empty and any segment in `parts` is in `high_layers`: record target `prefix + node.module`.
         - Else if `not node.module`: for each alias in `node.names`, if `alias.name` in `high_layers`, record target `prefix + alias.name`.
   - Also walk `ast.Call` nodes anywhere in the AST for dynamic imports:
     - If the call targets `importlib.import_module`, `import_module`, or `__import__` and has at least one positional argument that is a string literal (`ast.Constant` with `isinstance(arg.value, str)`):
       - Split `arg.value` on `"."`. If `len(parts) >= 2` and `parts[0]` in `pkg_names` and `parts[1]` in `high_layers`, record `{"file": rel_path, "line": node.lineno, "target": arg.value}`.
   - Deduplicate identical `(line, target)` pairs, sort by `(line, target)`, and return the list.

2. **Check personal / machine-specific paths (`check_personal_paths`)**:
   - Signature: `check_personal_paths(rel_path: str, source: str, forbidden_markers: list[str]) -> list[dict]`.
   - Parse `source` with `ast.parse`. If `SyntaxError`, return `[{"file": rel_path, "line": exc.lineno or 0, "marker": "syntax_error"}]`.
   - Inspect all string literals (`ast.Constant` where `isinstance(node.value, str)`) across the AST — intentionally including docstrings as well as code strings (only `#` comments are ignored) so personal paths cannot leak into public docstrings.
   - For each non-empty marker in `forbidden_markers`, if `marker in node.value`, record `{"file": rel_path, "line": node.lineno, "marker": marker}`.
   - Deduplicate identical `(line, marker)` pairs, sort by `(line, marker)`, and return the list.

3. **Check module-level config/env reads (`check_module_level_config_reads`)**:
   - Signature: `check_module_level_config_reads(rel_path: str, source: str, config_calls: list[str]) -> list[dict]`.
   - Parse `source` with `ast.parse`. If `SyntaxError`, return `[{"file": rel_path, "line": exc.lineno or 0, "call": "syntax_error"}]`.
   - Traverse module-level statements starting from `tree.body`:
     - Do NOT descend into `ast.FunctionDef`, `ast.AsyncFunctionDef`, or `ast.ClassDef`.
     - Do NOT descend into an `if __name__ == "__main__":` guard (an `ast.If` whose test is `ast.Compare` comparing `ast.Name(" __name__".strip())` with `ast.Eq()` and string constant `"__main__"`).
     - DO descend into other top-level compound statements (`ast.If`, `ast.Try`, `ast.With`, `ast.For`, `ast.While`, `ast.Match`) and simple statements (`ast.Assign`, `ast.AnnAssign`, `ast.AugAssign`, `ast.Expr`).
   - Within visited expressions:
     - For each `ast.Call`, resolve the dotted call chain when `node.func` is `ast.Name` or nested `ast.Attribute` ending in `ast.Name` (e.g. `os.environ.get` -> `"os.environ.get"`, `zhiyi_config.get_slot` -> `"zhiyi_config.get_slot"`, `get_slot` -> `"get_slot"`). Match if EITHER the full dotted name is in `config_calls` OR (when the rule in `config_calls` has no `"."`) the bare attribute/function tail name matches that rule. When matched, record the matched rule string from `config_calls` as `"call"`.
     - For each `ast.Subscript` whose `value` resolves to `"os.environ"` and `"os.environ"` is in `config_calls`, record `{"file": rel_path, "line": node.lineno, "call": "os.environ"}`.
   - Deduplicate identical `(line, call)` pairs, sort by `(line, call)`, and return the list.

4. **Format hygiene summary (`format_layer_violations`)**:
   - Signature: `format_layer_violations(layer_hits: list[dict], path_hits: list[dict], config_hits: list[dict]) -> dict`.
   - `total = len(layer_hits) + len(path_hits) + len(config_hits)`.
   - If `total == 0`: return `{"passed": True, "total": 0, "summary": "PASS: 0 layering/path/config violations"}`.
   - Otherwise build concise lines:
     - First line: `f"FAIL: {total} violation(s) (layer={len(layer_hits)}, personal_path={len(path_hits)}, import_config={len(config_hits)})"`
     - Up to 10 detail lines across the three lists (in order: `layer_hits`, `path_hits`, `config_hits`), formatted as:
       - layer: `f"  [layer] {h['file']}:{h['line']} -> {h['target']}"`
       - path: `f"  [path] {h['file']}:{h['line']} -> {h['marker']}"`
       - config: `f"  [config] {h['file']}:{h['line']} -> {h['call']}"`
     - If `total > 10`, append `f"  ... (+{total - 10} more)"`.
   - Return `{"passed": False, "total": total, "summary": "\n".join(lines)}`.

## Scope & Constraints
- Pure Python 3.11+ standard library only (`import ast`), zero file I/O, zero subprocesses, zero external dependencies.
- Every function must respect Zhiyi complexity limits (`paths <= 6`, `nesting <= 3`, `lines <= 25`).
