# Unit Spec: `lexer_scan_core`

- **Unit**: `lexer_scan_core` (Layer 1 — System Core, #3 in DAG)
- **Language**: Python 3.11+ (stdlib only, zero I/O, zero network, zero subprocess)
- **Dependencies**: None
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function

## Goal
Replace fragile multi-pass regex stripping (`#160`, where `"http://"` caused `measure_rust` to silently swallow entire functions) with a deterministic, single-pass left-to-right lexical blanker for all 5 supported languages (`python`, `rust`, `typescript`, `go`, `c`). Blank comment and string/char literal contents with ASCII spaces while strictly preserving every `\n` and total character length so downstream complexity and function-boundary analyzers see exact line/column offsets.

## Numbered Requirements

- **SPEC-1 (Language Normalization)**: Accept `lang` in `{"python", "rust", "typescript", "go", "c"}` (trimmed, case-insensitive). Any non-string or unsupported language MUST raise `ValueError`. Non-string `code` MUST raise `ValueError`.
- **SPEC-2 (Exact Length & Newline Preservation)**: `blank_code(lang, code)` returns a string of the EXACT same length as `code` (`len(out) == len(code)`), with `\n` preserved at every identical index. Code tokens outside comments and literals are preserved verbatim; comment and literal interiors (or delimiters + interiors for comments, interiors for strings so quotes remain balanced placeholders, e.g. `"      "`) are replaced by ASCII spaces `' '` (keeping `\n` intact on multi-line comments/strings). Specifically:
  - Comments (both line and block) are completely replaced by spaces (preserving `\n`).
  - String / char / raw-string / template literals preserve their outer quote/delimiter characters and replace only their interior characters with spaces (preserving `\n`), so downstream parsers never see unbalanced quotes or swallowed braces/keywords.
- **SPEC-3 (Single-Pass Priority & No Regex Traps)**: Scan left-to-right in one pass so:
  - `"http://"` in Rust/TS/Go/C does NOT start a line comment.
  - `"/* not a comment */"` does NOT start a block comment.
  - `// a "quote" in a comment` does NOT start a string.
  - Escaped quotes `\"` / `\'` inside normal strings do NOT close the string prematurely, and `\\"` DOES close the string.
  - Unterminated comments or strings at EOF are blanked cleanly to EOF without raising or looping infinitely.
- **SPEC-4 (Per-Language Rules)**:
  - **Python**: `#` line comments; `'...'`, `"..."`, `'''...'''`, `"""..."""` with backslash escapes (note: in raw strings `r"..."`, `\"` still avoids closing the quote in Python syntax!).
  - **Rust**: `//` line comments; **nested** `/* ... /* ... */ ... */` block comments; normal `"..."` with escapes; raw strings `r"..."`, `r#"..."#`, `br##"..."##`, `cr#"..."#` (arbitrary `#` count, multi-line, no backslash escapes inside raw strings); char/byte literals `'a'`, `'\n'`, `'\''`, `b'x'` **WITHOUT mistaking lifetimes like `'a`, `'static`, `&'a str` for char literals**!
  - **TypeScript**: `//` line comments; `/* ... */` non-nested block comments; `'...'`, `"..."`, and backtick template literals `` `...` `` with backslash escapes.
  - **Go**: `//` line comments; `/* ... */` non-nested block comments; `"..."` and `'a'` with backslash escapes; raw backtick strings `` `...` `` (multi-line, NO backslash escapes).
  - **C**: `//` line comments; `/* ... */` non-nested block comments; `"..."` and `'a'` with backslash escapes.

## Boundaries & Non-Goals
- Pure stdlib only, zero I/O, zero external parsers.
- Does NOT split functions or compute cyclomatic complexity (that belongs to `complexity_core`).
- Keep every helper function cleanly within `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` by decomposing per-token scanners (e.g., line comment, block comment, quoted string, Rust raw string, Rust char vs lifetime).
