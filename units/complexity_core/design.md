# Unit Design: `complexity_core`

- **Unit**: `complexity_core` (Layer 1 — System Core, #4 in DAG)
- **Language**: Python 3.11+ (stdlib only: `ast`, `re`, `textwrap`)
- **Direct Dependency**: `from zhiyi.core import lexer_scan_core`
- **I/O / Side Effects**: None (zero I/O, zero network, zero subprocess, zero global mutable state)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function (all 22 functions target `CC <= 5`, `nesting <= 3`, `lines <= 14`)

---

## 1. Module Constants

- `DEFAULT_LIMITS: dict[str, dict[str, int]]`
  ```python
  DEFAULT_LIMITS: dict[str, dict[str, int]] = {
      "python": {"max_cc": 6, "max_nesting": 3, "max_lines": 25},
      "rust": {"max_cc": 10, "max_nesting": 4, "max_lines": 40},
      "typescript": {"max_cc": 10, "max_nesting": 4, "max_lines": 40},
      "go": {"max_cc": 10, "max_nesting": 4, "max_lines": 40},
      "c": {"max_cc": 10, "max_nesting": 4, "max_lines": 45},
  }
  ```
- `_LIMIT_KEYS: frozenset[str] = frozenset({"max_cc", "max_nesting", "max_lines"})`
- `_METRIC_LIMIT_PAIRS: tuple[tuple[str, str], ...] = (("cc", "max_cc"), ("nesting", "max_nesting"), ("lines", "max_lines"))`
- `_PY_BRANCH_NODES: tuple[type[ast.AST], ...] = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)`
- `_PY_NESTING_NODES: tuple[type[ast.AST], ...] = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar, ast.With, ast.AsyncWith, ast.Match)`
- `_PY_SCOPE_NODES: tuple[type[ast.AST], ...] = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)`
- `_C_CONTROL_KEYWORDS: frozenset[str] = frozenset({"if", "for", "while", "switch", "else", "do", "return", "sizeof"})`
- `_CLIKE_FN_PATTERNS: dict[str, re.Pattern[str]]`:
  - `"rust"`: `re.compile(r"\bfn\s+([A-Za-z_][A-Za-z0-9_]*)\b[^{;]*\{")`
  - `"typescript"`: `re.compile(r"\bfunction\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?:<[^;{]*>)?\s*\([^)]*\)[^{;]*\{|\b(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=;{]*)?=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=;{]*)?=>\s*\{")`
  - `"go"`: `re.compile(r"\bfunc\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[[^\]]*\]\s*)?\([^{;]*\{")`
  - `"c"`: `re.compile(r"^[ \t]*(?:[A-Za-z_][A-Za-z0-9_\s\*]*?)\b([A-Za-z_][A-Za-z0-9_]*)\s*\([^;{}]*\)\s*\{", re.MULTILINE)`
- `_CLIKE_BRANCH_PATTERNS: dict[str, re.Pattern[str]]`:
  - `"rust"`: `re.compile(r"\b(?:if|for|while|loop)\b|&&|\|\||=>")`
  - `"typescript"`: `re.compile(r"\b(?:if|for|while|case|catch)\b|&&|\|\||\?\?|(?<!\?)\?(?![?.:])")`
  - `"go"`: `re.compile(r"\b(?:if|for|case)\b|&&|\|\|")`
  - `"c"`: `re.compile(r"\b(?:if|for|while|case)\b|&&|\|\||\?")`

---

## 2. Locked Function List ("法") — 22 Functions Total (5 Public, 17 Private)

### Public API (5 Functions)

| Function | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
|---|---|---|---|---|---|
| `default_limits` | `(lang: str) -> dict[str, int]` | Normalize `lang` via `lexer_scan_core.normalize_lang(lang)` and return `dict(DEFAULT_LIMITS[norm])`. (SPEC-COMP-01) | 1 | 0 | 2 |
| `extract_functions` | `(lang: str, code: str) -> list[dict[str, object]]` | Normalize `lang`, validate `isinstance(code, str)` (`TypeError` otherwise), dispatch to `_extract_python_functions(code)` or `_extract_clike_functions(norm, code)`. (SPEC-COMP-02, SPEC-COMP-03) | 3 | 1 | 6 |
| `measure_function` | `(lang: str, func_body: str) -> dict[str, int]` | Normalize `lang`, validate `isinstance(func_body, str)` (`TypeError` otherwise). If `"python"`, return `_measure_python_body(func_body)`. Otherwise blank via `lexer_scan_core.blank_code(norm, func_body)` and return `{"cc": 1 + len(_CLIKE_BRANCH_PATTERNS[norm].findall(blanked)), "nesting": _clike_max_nesting(blanked), "lines": _count_non_empty_lines(blanked)}`. (SPEC-COMP-04..06) | 3 | 1 | 11 |
| `check_limits` | `(lang: str, metrics: dict[str, int], limits: dict[str, int] \| None = None) -> dict[str, object]` | Resolve effective limits via `_resolve_limits(lang, limits)`, validate metrics via `_validate_metrics(metrics)`, collect violations in `_METRIC_LIMIT_PAIRS` order where `actual > limit`, return `{"passed": not violations, "limits": eff, "violations": violations}`. (SPEC-COMP-07) | 3 | 0 | 9 |
| `analyze_code` | `(lang: str, code: str, limits: dict[str, int] \| None = None) -> dict[str, object]` | Normalize `lang`, validate `isinstance(code, str)` (`TypeError`), resolve `eff = _resolve_limits(norm, limits)` upfront, extract functions, map each via `_analyze_one_function(norm, fn, eff)`, return `{"lang": norm, "passed": all(r["passed"] for r in results), "limits": eff, "functions": results}`. (SPEC-COMP-08) | 4 | 1 | 12 |

### Private Validation, Counting & Orchestration Helpers (6 Functions)

| Function | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
|---|---|---|---|---|---|
| `_require_int` | `(value: object, name: str, min_val: int) -> int` | Reject `bool` or non-`int` with `TypeError`; reject `value < min_val` with `ValueError`; return `value`. | 4 | 1 | 6 |
| `_resolve_limits` | `(lang: str, limits: dict[str, int] \| None) -> dict[str, int]` | Start with `default_limits(lang)`. If `limits is None`, return it. If not `dict`, raise `TypeError`. For each `key, val`, verify `key in _LIMIT_KEYS` (`ValueError`) and `_require_int(val, key, 1)`. | 5 | 2 | 11 |
| `_validate_metrics` | `(metrics: dict[str, int]) -> dict[str, int]` | Reject non-`dict` with `TypeError`. For each `m_key, _ in _METRIC_LIMIT_PAIRS`, require `m_key in metrics` (`ValueError`) and `_require_int(metrics[m_key], m_key, 0)`. Return validated dict. | 4 | 2 | 9 |
| `_count_non_empty_lines` | `(blanked: str) -> int` | Return `sum(1 for line in blanked.splitlines() if line.strip())`. | 3 | 0 | 2 |
| `_parse_python_ast` | `(code: str) -> ast.Module` | Return `ast.parse(code)`; catch `SyntaxError` and re-raise `ValueError(f"Invalid Python syntax: {exc.msg}") from exc`. | 2 | 1 | 5 |
| `_analyze_one_function` | `(lang: str, fn: dict[str, object], eff: dict[str, int]) -> dict[str, object]` | Measure `fn["body"]` via `measure_function(lang, ...)`, evaluate via `check_limits(lang, metrics, eff)`, and return the merged function report dict (`name`, `start_line`, `end_line`, `cc`, `nesting`, `lines`, `passed`, `violations`). | 1 | 0 | 12 |

### Private Python AST Helpers (7 Functions)

| Function | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
|---|---|---|---|---|---|
| `_extract_python_functions` | `(code: str) -> list[dict[str, object]]` | Parse via `_parse_python_ast(code)`, collect all `ast.FunctionDef`/`ast.AsyncFunctionDef` via `ast.walk`, sort by `(lineno, col_offset)`, slice original `code.splitlines()` from `start_line - 1` to `end_line`. | 5 | 1 | 13 |
| `_is_py_default_case` | `(node: ast.match_case) -> bool` | Return `False` if `node.guard is not None`; else return `isinstance(node.pattern, ast.MatchAs) and node.pattern.pattern is None`. | 3 | 1 | 4 |
| `_py_node_cc_delta` | `(node: ast.AST) -> int` | Return `1` for `_PY_BRANCH_NODES`, `len(node.values) - 1` for `ast.BoolOp`, `1 + len(node.ifs)` for `ast.comprehension`, `int(not _is_py_default_case(node))` for `ast.match_case`, else `0`. | 5 | 1 | 10 |
| `_py_body_cc` | `(stmts: list[ast.stmt]) -> int` | Iterative stack walk over `stmts` starting at `total = 1`; skip nodes in `_PY_SCOPE_NODES`; accumulate `_py_node_cc_delta(node)` and push `ast.iter_child_nodes(node)`. | 3 | 2 | 10 |
| `_is_py_elif_chain` | `(node: ast.AST) -> bool` | Return `isinstance(node, ast.If) and len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If)` (written as early-return `if not isinstance(node, ast.If) or len(node.orelse) != 1: return False`). | 3 | 1 | 4 |
| `_py_node_nesting` | `(node: ast.AST, depth: int) -> int` | If `isinstance(node, _PY_SCOPE_NODES)`, return `depth`. Compute `next_d = depth + int(isinstance(node, _PY_NESTING_NODES))`. If `_is_py_elif_chain(node)`, recurse on `node.body` at `next_d` and `node.orelse[0]` at `depth`. Otherwise recurse on `ast.iter_child_nodes(node)` at `next_d`. | 5 | 1 | 9 |
| `_measure_python_body` | `(func_body: str) -> dict[str, int]` | Dedent via `textwrap.dedent(func_body)`, parse via `_parse_python_ast`, blank original `func_body` via `lexer_scan_core.blank_code("python", func_body)` for `lines`. If `len(tree.body) == 1` and `tree.body[0]` is `FunctionDef`/`AsyncFunctionDef`, measure `tree.body[0].body`; else `tree.body`. Return `{"cc", "nesting", "lines"}`. | 4 | 1 | 10 |

### Private C-like Language Helpers (4 Functions)

| Function | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
|---|---|---|---|---|---|
| `_find_matching_brace` | `(blanked: str, open_pos: int) -> int` | Scan `blanked` from `open_pos` tracking `{` (`+1`) and `}` (`-1`), returning the first index where `depth == 0`, or `len(blanked) - 1` if unterminated. | 5 | 3 | 11 |
| `_build_clike_record` | `(blanked: str, src_lines: list[str], match: re.Match[str], name: str) -> tuple[dict[str, object], int]` | Locate `close_pos = _find_matching_brace(blanked, match.end() - 1)`, compute 1-based `start_line` and `end_line` via `blanked.count("\n", 0, offset) + 1`, slice `body = "\n".join(src_lines[start_line - 1 : end_line])`, and return `(record_dict, close_pos + 1)`. | 1 | 0 | 8 |
| `_extract_clike_functions` | `(lang: str, code: str) -> list[dict[str, object]]` | Blank `code` via `lexer_scan_core.blank_code(lang, code)`, loop with `_CLIKE_FN_PATTERNS[lang].search(blanked, pos)`, read `name = match.group(match.lastindex)`, skip `lang == "c" and name in _C_CONTROL_KEYWORDS`, delegate record assembly and next offset to `_build_clike_record(blanked, src_lines, match, name)`. | 5 | 2 | 14 |
| `_clike_max_nesting` | `(blanked: str) -> int` | Single pass over `blanked` tracking `{` (`depth += 1; max_depth = max(max_depth, depth)`) and `}` (`depth = max(0, depth - 1)`), returning `max(0, max_depth - 1)`. | 4 | 2 | 10 |

---

## 3. Data Schemas

### Function Record (`extract_functions` item)
```python
{
    "name": str,         # function identifier
    "start_line": int,   # 1-based inclusive
    "end_line": int,     # 1-based inclusive
    "body": str,         # original source lines [start_line..end_line] joined by "\n"
}
```

### Metrics Dict (`measure_function` return)
```python
{
    "cc": int,       # >= 1
    "nesting": int,  # >= 0
    "lines": int,    # >= 0
}
```

### Gate Check Result (`check_limits` return)
```python
{
    "passed": bool,
    "limits": {"max_cc": int, "max_nesting": int, "max_lines": int},
    "violations": [
        {"metric": "cc" | "nesting" | "lines", "actual": int, "limit": int},
    ],
}
```

### Analysis Report (`analyze_code` return)
```python
{
    "lang": str,
    "passed": bool,
    "limits": {"max_cc": int, "max_nesting": int, "max_lines": int},
    "functions": [
        {
            "name": str,
            "start_line": int,
            "end_line": int,
            "cc": int,
            "nesting": int,
            "lines": int,
            "passed": bool,
            "violations": [
                {"metric": str, "actual": int, "limit": int},
            ],
        },
    ],
}
```

---

## 4. Algorithm & Edge-Case Notes

1. **Dependency Integration (`lexer_scan_core`)**:
   - `normalize_lang(lang)` is the single source of truth for language normalization and raises `ValueError` for non-`str` or unsupported languages.
   - `blank_code(lang, code)` guarantees `len(blanked) == len(code)` and identical `\n` offsets, so `blanked.count("\n", 0, offset) + 1` yields exact 1-based line numbers in original `code`.
2. **Python Dedenting & Scope Isolation**:
   - `_measure_python_body` runs `textwrap.dedent(func_body)` before `_parse_python_ast` so indented class methods and nested functions extracted by `extract_functions` parse cleanly.
   - `_py_body_cc` and `_py_node_nesting` stop at `_PY_SCOPE_NODES` (`FunctionDef`, `AsyncFunctionDef`, `ClassDef`) so nested definitions are measured independently without inflating their enclosing function.
3. **Complexity Budget Verification**:
   - Highest estimated CC across all 22 functions: **5** (ceiling: 6).
   - Highest estimated nesting across all 22 functions: **3** (ceiling: 3).
   - Highest estimated non-empty lines across all 22 functions: **14** (ceiling: 25).
   - `complexity_core` itself will pass `analyze_code("python", ...)` against Python's `6 / 3 / 25` gate.
