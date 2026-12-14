"""Pure function extraction, complexity metrics, and gate evaluation core."""

import ast
import re
import textwrap

from zhiyi.core import lexer_scan_core

DEFAULT_LIMITS: dict[str, dict[str, int]] = {
    "python": {"max_cc": 6, "max_nesting": 3, "max_lines": 25},
    "rust": {"max_cc": 10, "max_nesting": 4, "max_lines": 40},
    "typescript": {"max_cc": 10, "max_nesting": 4, "max_lines": 40},
    "go": {"max_cc": 10, "max_nesting": 4, "max_lines": 40},
    "c": {"max_cc": 10, "max_nesting": 4, "max_lines": 45},
}

_LIMIT_KEYS: frozenset[str] = frozenset({"max_cc", "max_nesting", "max_lines"})

_METRIC_LIMIT_PAIRS: tuple[tuple[str, str], ...] = (
    ("cc", "max_cc"),
    ("nesting", "max_nesting"),
    ("lines", "max_lines"),
)

_PY_BRANCH_NODES: tuple[type[ast.AST], ...] = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.IfExp,
)

_PY_NESTING_NODES: tuple[type[ast.AST], ...] = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.TryStar,
    ast.With,
    ast.AsyncWith,
    ast.Match,
)

_PY_SCOPE_NODES: tuple[type[ast.AST], ...] = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
)

_C_CONTROL_KEYWORDS: frozenset[str] = frozenset(
    {"if", "for", "while", "switch", "else", "do", "return", "sizeof"}
)

_CLIKE_FN_PATTERNS: dict[str, re.Pattern[str]] = {
    "rust": re.compile(r"\bfn\s+([A-Za-z_][A-Za-z0-9_]*)\b[^{;]*\{"),
    "typescript": re.compile(
        r"\bfunction\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?:<[^;{]*>)?\s*\([^)]*\)[^{;]*\{"
        r"|\b(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=;{]*)?=\s*"
        r"(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=;{]*)?=>\s*\{"
    ),
    "go": re.compile(
        r"\bfunc\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[[^\]]*\]\s*)?\([^{;]*\{"
    ),
    "c": re.compile(
        r"^[ \t]*(?:[A-Za-z_][A-Za-z0-9_\s\*]*?)\b([A-Za-z_][A-Za-z0-9_]*)\s*\([^;{}]*\)\s*\{",
        re.MULTILINE,
    ),
}

_CLIKE_BRANCH_PATTERNS: dict[str, re.Pattern[str]] = {
    "rust": re.compile(r"\b(?:if|for|while|loop)\b|&&|\|\||=>"),
    "typescript": re.compile(
        r"\b(?:if|for|while|case|catch)\b|&&|\|\||\?\?|(?<!\?)\?(?![?.:])"
    ),
    "go": re.compile(r"\b(?:if|for|case)\b|&&|\|\|"),
    "c": re.compile(r"\b(?:if|for|while|case)\b|&&|\|\||\?"),
}


def _require_int(value: object, name: str, min_val: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int")
    if value < min_val:
        raise ValueError(f"{name} must be >= {min_val}")
    return value


def _resolve_limits(
    lang: str, limits: dict[str, int] | None
) -> dict[str, int]:
    eff = default_limits(lang)
    if limits is None:
        return eff
    if not isinstance(limits, dict):
        raise TypeError("limits must be a dict or None")
    for key, val in limits.items():
        if key not in _LIMIT_KEYS:
            raise ValueError(f"Unknown limit key: {key!r}")
        eff[key] = _require_int(val, key, 1)
    return eff


def _validate_metrics(metrics: dict[str, int]) -> dict[str, int]:
    if not isinstance(metrics, dict):
        raise TypeError("metrics must be a dict")
    out: dict[str, int] = {}
    for m_key, _ in _METRIC_LIMIT_PAIRS:
        if m_key not in metrics:
            raise ValueError(f"Missing metric: {m_key!r}")
        out[m_key] = _require_int(metrics[m_key], m_key, 0)
    return out


def _count_non_empty_lines(blanked: str) -> int:
    return sum(1 for line in blanked.splitlines() if line.strip())


def _parse_python_ast(code: str) -> ast.Module:
    try:
        return ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"Invalid Python syntax: {exc.msg}") from exc


def _analyze_one_function(
    lang: str, fn: dict[str, object], eff: dict[str, int]
) -> dict[str, object]:
    body = str(fn["body"])
    metrics = measure_function(lang, body)
    check = check_limits(lang, metrics, eff)
    return {
        "name": fn["name"],
        "start_line": fn["start_line"],
        "end_line": fn["end_line"],
        "cc": metrics["cc"],
        "nesting": metrics["nesting"],
        "lines": metrics["lines"],
        "passed": check["passed"],
        "violations": check["violations"],
    }


def _extract_python_functions(code: str) -> list[dict[str, object]]:
    tree = _parse_python_ast(code)
    lines = code.splitlines()
    nodes = [
        n
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    nodes.sort(key=lambda n: (n.lineno, n.col_offset))
    out: list[dict[str, object]] = []
    for node in nodes:
        start = node.lineno
        end = node.end_lineno or start
        body = "\n".join(lines[start - 1 : end])
        out.append(
            {"name": node.name, "start_line": start, "end_line": end, "body": body}
        )
    return out


def _is_py_default_case(node: ast.match_case) -> bool:
    if node.guard is not None:
        return False
    return isinstance(node.pattern, ast.MatchAs) and node.pattern.pattern is None


def _py_node_cc_delta(node: ast.AST) -> int:
    if isinstance(node, _PY_BRANCH_NODES):
        return 1
    if isinstance(node, ast.BoolOp):
        return len(node.values) - 1
    if isinstance(node, ast.comprehension):
        return 1 + len(node.ifs)
    if isinstance(node, ast.match_case):
        return int(not _is_py_default_case(node))
    return 0


def _py_body_cc(stmts: list[ast.stmt]) -> int:
    total = 1
    stack: list[ast.AST] = list(stmts)
    while stack:
        node = stack.pop()
        if isinstance(node, _PY_SCOPE_NODES):
            continue
        total += _py_node_cc_delta(node)
        stack.extend(ast.iter_child_nodes(node))
    return total


def _is_py_elif_chain(node: ast.AST) -> bool:
    if not isinstance(node, ast.If) or len(node.orelse) != 1:
        return False
    return isinstance(node.orelse[0], ast.If)


def _py_node_nesting(node: ast.AST, depth: int) -> int:
    if isinstance(node, _PY_SCOPE_NODES):
        return depth
    next_d = depth + int(isinstance(node, _PY_NESTING_NODES))
    if _is_py_elif_chain(node):
        body_max = max(
            (_py_node_nesting(c, next_d) for c in node.body), default=next_d
        )
        return max(body_max, _py_node_nesting(node.orelse[0], depth))
    return max(
        (_py_node_nesting(c, next_d) for c in ast.iter_child_nodes(node)),
        default=next_d,
    )


def _measure_python_body(func_body: str) -> dict[str, int]:
    tree = _parse_python_ast(textwrap.dedent(func_body))
    blanked = lexer_scan_core.blank_code("python", func_body)
    stmts: list[ast.stmt] = tree.body
    if len(stmts) == 1 and isinstance(
        stmts[0], (ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        stmts = stmts[0].body
    nesting = max((_py_node_nesting(s, 0) for s in stmts), default=0)
    return {
        "cc": _py_body_cc(stmts),
        "nesting": nesting,
        "lines": _count_non_empty_lines(blanked),
    }


def _find_matching_brace(blanked: str, open_pos: int) -> int:
    depth = 0
    for idx in range(open_pos, len(blanked)):
        ch = blanked[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return idx
    return len(blanked) - 1


def _build_clike_record(
    blanked: str, src_lines: list[str], match: re.Match[str], name: str
) -> tuple[dict[str, object], int]:
    close_pos = _find_matching_brace(blanked, match.end() - 1)
    start_line = blanked.count("\n", 0, match.start()) + 1
    end_line = blanked.count("\n", 0, close_pos) + 1
    body = "\n".join(src_lines[start_line - 1 : end_line])
    rec: dict[str, object] = {
        "name": name,
        "start_line": start_line,
        "end_line": end_line,
        "body": body,
    }
    return rec, close_pos + 1


def _extract_clike_functions(lang: str, code: str) -> list[dict[str, object]]:
    blanked = lexer_scan_core.blank_code(lang, code)
    src_lines = code.splitlines()
    pattern = _CLIKE_FN_PATTERNS[lang]
    out: list[dict[str, object]] = []
    pos = 0
    while True:
        match = pattern.search(blanked, pos)
        if match is None:
            break
        name = match.group(match.lastindex)
        if lang == "c" and name in _C_CONTROL_KEYWORDS:
            pos = match.end()
            continue
        rec, pos = _build_clike_record(blanked, src_lines, match, name)
        out.append(rec)
    return out


def _clike_max_nesting(blanked: str) -> int:
    depth = 0
    max_depth = 0
    for ch in blanked:
        if ch == "{":
            depth += 1
            max_depth = max(max_depth, depth)
        elif ch == "}":
            depth = max(0, depth - 1)
    return max(0, max_depth - 1)


def default_limits(lang: str) -> dict[str, int]:
    return dict(DEFAULT_LIMITS[lexer_scan_core.normalize_lang(lang)])


def extract_functions(lang: str, code: str) -> list[dict[str, object]]:
    norm = lexer_scan_core.normalize_lang(lang)
    if not isinstance(code, str):
        raise TypeError(f"code must be a str, got {type(code).__name__}")
    if norm == "python":
        return _extract_python_functions(code)
    return _extract_clike_functions(norm, code)


def measure_function(lang: str, func_body: str) -> dict[str, int]:
    norm = lexer_scan_core.normalize_lang(lang)
    if not isinstance(func_body, str):
        raise TypeError(
            f"func_body must be a str, got {type(func_body).__name__}"
        )
    if norm == "python":
        return _measure_python_body(func_body)
    blanked = lexer_scan_core.blank_code(norm, func_body)
    return {
        "cc": 1 + len(_CLIKE_BRANCH_PATTERNS[norm].findall(blanked)),
        "nesting": _clike_max_nesting(blanked),
        "lines": _count_non_empty_lines(blanked),
    }


def check_limits(
    lang: str,
    metrics: dict[str, int],
    limits: dict[str, int] | None = None,
) -> dict[str, object]:
    eff = _resolve_limits(lang, limits)
    vals = _validate_metrics(metrics)
    violations = [
        {"metric": m_key, "actual": vals[m_key], "limit": eff[l_key]}
        for m_key, l_key in _METRIC_LIMIT_PAIRS
        if vals[m_key] > eff[l_key]
    ]
    return {"passed": not violations, "limits": eff, "violations": violations}


def analyze_code(
    lang: str,
    code: str,
    limits: dict[str, int] | None = None,
) -> dict[str, object]:
    norm = lexer_scan_core.normalize_lang(lang)
    if not isinstance(code, str):
        raise TypeError(f"code must be a str, got {type(code).__name__}")
    eff = _resolve_limits(norm, limits)
    fns = extract_functions(norm, code)
    results = [_analyze_one_function(norm, fn, eff) for fn in fns]
    return {
        "lang": norm,
        "passed": all(r["passed"] for r in results),
        "limits": eff,
        "functions": results,
    }
