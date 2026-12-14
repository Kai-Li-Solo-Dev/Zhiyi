# Unit Spec: `complexity_core`

- **Unit**: `complexity_core` (Layer 1 — System Core, #4 in DAG)
- **Language**: Python 3.11+ (stdlib only: `ast`, `re`, `textwrap`; zero I/O, zero network, zero subprocess)
- **Direct Dependency**: `zhiyi.core.lexer_scan_core` (`normalize_lang`, `blank_code`)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Provide deterministic function boundary extraction, cyclomatic complexity (`cc`), maximum nesting depth (`nesting`), non-empty line counting (`lines`), and per-language complexity gate evaluation across all 5 Zhiyi languages (`python`, `rust`, `typescript`, `go`, `c`). Python analysis uses stdlib `ast` (with `lexer_scan_core.blank_code` for comment-free line counts); C-like languages (`rust`, `typescript`, `go`, `c`) operate exclusively on `lexer_scan_core.blank_code` output so comments, strings, raw strings, template literals, and Rust lifetimes never corrupt brace matching or branch counting (`#160` `"http://"` regression immunity).

## Numbered Requirements

- **SPEC-COMP-01 (Language Support & Default Limits)**:
  - Support the 5 normalized languages via `lexer_scan_core.normalize_lang(lang)`: `"python"`, `"rust"`, `"typescript"`, `"go"`, `"c"`.
  - Provide explicit default ceilings via `default_limits(lang)` returning a fresh dict `{"max_cc": int, "max_nesting": int, "max_lines": int}`:
    - `python`: `{"max_cc": 6, "max_nesting": 3, "max_lines": 25}`
    - `rust`: `{"max_cc": 10, "max_nesting": 4, "max_lines": 40}`
    - `typescript`: `{"max_cc": 10, "max_nesting": 4, "max_lines": 40}`
    - `go`: `{"max_cc": 10, "max_nesting": 4, "max_lines": 40}`
    - `c`: `{"max_cc": 10, "max_nesting": 4, "max_lines": 45}`
  - Mutating the returned dict MUST NOT affect subsequent calls.

- **SPEC-COMP-02 (Function Boundary Extraction — Python)**:
  - `extract_functions("python", code)` parses `code` with `ast.parse` and returns every `ast.FunctionDef` and `ast.AsyncFunctionDef` (top-level, class methods, and nested functions) sorted by `(lineno, col_offset)`.
  - Each record has schema `{"name": str, "start_line": int, "end_line": int, "body": str}` where `start_line` and `end_line` are 1-based inclusive line numbers and `body` is the exact slice of original source lines joined by `"\n"`.
  - Empty or function-less source returns `[]`. Invalid Python syntax raises `ValueError`.

- **SPEC-COMP-03 (Function Boundary Extraction — C-like Languages)**:
  - `extract_functions(lang, code)` for `rust`, `typescript`, `go`, and `c` first blanks comments and literals via `lexer_scan_core.blank_code(lang, code)` so braces and tokens inside comments, strings, raw strings, or template literals are ignored.
  - Matches non-overlapping function definitions and locates each closing `}` by balanced brace depth on the blanked source, advancing past each matched function's closing `}`:
    - **Rust**: `fn <name>... { ... }` (including `pub`/`async`/`unsafe`/`extern`, generics, lifetimes, `->`, `where`, and methods inside `impl` blocks; ignores bodyless trait declarations ending in `;`).
    - **TypeScript**: named `function <name>(...) { ... }` declarations and `const`/`let`/`var <name> = ... => { ... }` arrow-function bindings.
    - **Go**: `func [receiver] <name>[generics](...) ... { ... }` declarations and methods (ignores anonymous `func(...)` closures).
    - **C**: function definitions `<ret> <name>(...) { ... }` including Allman-style newlines (ignores prototypes ending in `;` and control-flow keywords `if`/`for`/`while`/`switch`/`else`/`do`/`return`/`sizeof`).
  - Returns records with the same schema `{"name", "start_line", "end_line", "body"}` using original (unblanked) lines for `body`.

- **SPEC-COMP-04 (Non-Empty Line Counting)**:
  - For all 5 languages, `lines` equals the count of lines in `lexer_scan_core.blank_code(lang, func_body).splitlines()` where `line.strip()` is non-empty.
  - Blank lines and comment-only lines are excluded; empty or comment-only input yields `lines == 0`.

- **SPEC-COMP-05 (Cyclomatic Complexity & Nesting — Python)**:
  - `measure_function("python", func_body)` dedents `func_body` (`textwrap.dedent`) before `ast.parse` so extracted class methods and nested functions parse cleanly. Invalid syntax raises `ValueError`.
  - When the parsed module contains a single `FunctionDef`/`AsyncFunctionDef`, measure its `.body`; otherwise measure `tree.body`. Nested `FunctionDef`, `AsyncFunctionDef`, and `ClassDef` subtrees are excluded from the outer function's `cc` and `nesting`.
  - **Python `cc`** starts at `1` and adds:
    - `+1` per `ast.If` (including `elif`), `ast.For`, `ast.AsyncFor`, `ast.While`, `ast.ExceptHandler`, `ast.IfExp`.
    - `+(len(node.values) - 1)` per `ast.BoolOp` (`and`/`or`).
    - `+(1 + len(comp.ifs))` per `ast.comprehension`.
    - `+1` per `ast.match_case` except unguarded wildcard `case _:` (`MatchAs` with `pattern is None` and `guard is None`).
  - **Python `nesting`** starts at `0` for flat statements and increments by `1` when entering `ast.If`, `ast.For`, `ast.AsyncFor`, `ast.While`, `ast.Try`, `ast.TryStar`, `ast.With`, `ast.AsyncWith`, or `ast.Match`. An `elif` chain (`orelse == [ast.If(...)]`) stays at the same nesting depth as its parent `if`.

- **SPEC-COMP-06 (Cyclomatic Complexity & Nesting — C-like Languages)**:
  - `measure_function(lang, func_body)` blanks `func_body` via `lexer_scan_core.blank_code(lang, func_body)` before counting.
  - **C-like `cc`** starts at `1` and adds `+1` per match of the language's branch token pattern on the blanked body:
    - `rust`: `\b(?:if|for|while|loop)\b|&&|\|\||=>`
    - `typescript`: `\b(?:if|for|while|case|catch)\b|&&|\|\||\?\?|(?<!\?)\?(?![?.:])` (counts `??` once and ternary `?` once; ignores optional parameter `?:` and optional chaining `?.`)
    - `go`: `\b(?:if|for|case)\b|&&|\|\|`
    - `c`: `\b(?:if|for|while|case)\b|&&|\|\||\?`
  - **C-like `nesting`** tracks `{` (`+1`) and `}` (`max(0, depth - 1)`) on the blanked body and returns `max(0, max_brace_depth - 1)` so the function's outer `{ ... }` has nesting `0`, an `if`/`else if`/`else` block has nesting `1`, and nested blocks increment by `1` per level.

- **SPEC-COMP-07 (Limit Resolution & Gate Evaluation)**:
  - `check_limits(lang, metrics, limits=None)` resolves effective limits by starting from `default_limits(lang)` and applying any partial or full overrides in `limits`.
  - A metric passes iff `actual <= limit` (exact equality passes).
  - Violations are reported in deterministic order `("cc", "nesting", "lines")`, each as `{"metric": str, "actual": int, "limit": int}`.
  - Returns `{"passed": bool, "limits": dict[str, int], "violations": list[dict[str, object]]}`.

- **SPEC-COMP-08 (End-to-End File Analysis)**:
  - `analyze_code(lang, code, limits=None)` validates `lang`, `code`, and `limits` upfront (even when `code` contains zero functions), extracts all functions, measures each function, checks each against effective limits, and returns:
    `{"lang": normalized_lang, "passed": bool, "limits": effective_limits, "functions": [...]}`.
  - Each item in `"functions"` contains `{"name", "start_line", "end_line", "cc", "nesting", "lines", "passed", "violations"}`.
  - Source with zero functions returns `"passed": True` and `"functions": []`.

- **SPEC-COMP-09 (Error & Type Contracts)**:
  - Invalid or non-string `lang`: raises `ValueError` (delegated to `lexer_scan_core.normalize_lang`).
  - Non-`str` `code` or `func_body`: raises `TypeError`.
  - Non-`dict` (and non-`None`) `limits`, or non-`dict` `metrics`: raises `TypeError`.
  - `bool` or non-`int` values in `limits` or `metrics`: raises `TypeError`.
  - Unknown keys in `limits`, limit values `< 1`, missing required keys in `metrics`, or negative values in `metrics`: raises `ValueError`.
  - Invalid Python syntax in `extract_functions`, `measure_function`, or `analyze_code`: raises `ValueError`.

## Invariants
1. Zero file, network, subprocess, or environment I/O; zero global mutable state.
2. `cc >= 1`, `nesting >= 0`, `lines >= 0` for every valid `measure_function` call.
3. `analyze_code(lang, code, limits)["passed"]` is `True` iff every entry in `"functions"` has `entry["passed"] is True`.
4. All comments and string/char/raw-string/template literals (including Rust `"http://"`) are blanked via `lexer_scan_core.blank_code` before any C-like boundary/branch/brace/line scan.
