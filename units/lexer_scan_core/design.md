# Unit Design: `lexer_scan_core`

- **Unit**: `lexer_scan_core` (Layer 1 — System Core, #3 in DAG)
- **Language**: Python 3.11+ (stdlib only: `collections.abc.Callable`)
- **I/O / Side Effects**: None (zero I/O, zero network, zero subprocess, zero global mutable state)
- **Complexity Ceiling**: `CC <= 6`, `nesting <= 3`, `non-empty lines <= 25` per function (all functions below target `CC <= 5`, `nesting <= 2`, `lines <= 15`)
- **Algorithm**: Single-pass left-to-right lexical scanner (`O(N)` time, `O(N)` output buffer) driven by a per-language step dispatch table. No regex.

---

## 1. Module Constants

- `SUPPORTED_LANGS: frozenset[str] = frozenset({"python", "rust", "typescript", "go", "c"})`
- `_LANG_STEPPERS: dict[str, Callable[[str, int], tuple[str, int] | None]]`
  - Maps each normalized language name to its single-step scanner (`_step_python`, `_step_rust`, `_step_typescript`, `_step_go`, `_step_c`).

---

## 2. Locked Function List

### Public API

| Function | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
|---|---|---|---|---|---|
| `normalize_lang` | `(lang: str) -> str` | Validate `isinstance(lang, str)`, strip & lowercase, verify membership in `SUPPORTED_LANGS`; raise `ValueError` otherwise. (SPEC-1) | 3 | 1 | 6 |
| `blank_code` | `(lang: str, code: str) -> str` | Validate `isinstance(code, str)` (raise `ValueError` otherwise), resolve stepper via `normalize_lang(lang)`, scan left-to-right in a single pass preserving exact length and every `\n`. (SPEC-1..4) | 4 | 2 | 15 |

### Private Lexical Helpers

| Function | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
|---|---|---|---|---|---|
| `_blank_span` | `(text: str) -> str` | Replace every character in `text` except `\n` with ASCII space `' '`, preserving exact length and `\n` indices. | 3 | 0 | 1 |
| `_is_ident_char` | `(ch: str) -> bool` | Return `ch.isalnum() or ch == "_"` for identifier-boundary checks (Rust raw string prefix guard). | 2 | 0 | 1 |
| `_scan_line_comment` | `(code: str, pos: int) -> tuple[str, int]` | Scan from `pos` (`#` or `//`) up to (excluding) the next `\n` or EOF; return `" " * (end - pos), end`. | 2 | 0 | 3 |
| `_scan_block_comment` | `(code: str, pos: int) -> tuple[str, int]` | Scan non-nested `/* ... */` starting at `pos` (to `*/` or EOF); return `_blank_span(code[pos:end]), end`. | 2 | 0 | 3 |
| `_scan_nested_block_comment` | `(code: str, pos: int) -> tuple[str, int]` | Scan Rust nested `/* ... /* ... */ ... */` starting at `pos` tracking `depth` (`/*` increments, `*/` decrements, EOF stops cleanly); return `_blank_span(code[pos:i]), i`. | 5 | 2 | 14 |
| `_scan_quoted_literal` | `(code: str, pos: int, quote: str, allow_escape: bool) -> tuple[str, int]` | Scan single-char delimited literal (`"`, `'`, or `` ` ``). Preserve opening `quote` and (if closed) closing `quote`; blank interior via `_blank_span`. When `allow_escape=True`, `\` skips the next char so `\"`/`\'` do not close and `\\"` closes. Unterminated literals blank cleanly to EOF. | 5 | 2 | 11 |
| `_scan_triple_quoted` | `(code: str, pos: int, delim: str) -> tuple[str, int]` | Scan Python `'''...'''` or `"""..."""` with backslash escapes. Preserve opening 3-char `delim` and (if closed) closing 3-char `delim`; blank interior via `_blank_span` (to EOF if unterminated). | 4 | 2 | 11 |
| `_rust_raw_prefix_len` | `(code: str, pos: int) -> int` | Return `0` if `pos > 0` and `code[pos - 1]` is an identifier char; return `2` for `br`/`cr`, `1` for `r`, else `0`. | 5 | 1 | 5 |
| `_match_rust_raw_open` | `(code: str, pos: int) -> tuple[int, int] | None` | Using `_rust_raw_prefix_len`, advance past zero or more `#` (`while code.startswith("#", i)`); if `code.startswith('"', i)`, return `(quote_idx, hash_count)`, else `None` (avoids matching Rust raw identifiers like `r#type`). | 4 | 1 | 9 |
| `_scan_rust_raw_string` | `(code: str, pos: int) -> tuple[str, int] | None` | Call `_match_rust_raw_open`; search for closing `'"' + '#' * hashes` starting at `qidx + 1` (no backslash escapes). Preserve opening `code[pos : qidx + 1]` and (if closed) closing `code[close : end]`; blank interior via `_blank_span`. | 3 | 1 | 9 |
| `_scan_rust_escaped_char` | `(code: str, pos: int) -> tuple[str, int] | None` | Given `code[pos] == "'"` and `code[pos + 1] == "\\"`: guard `if code[pos + 2 : pos + 3] in ("", "\n"): return None`, compute `end_line = code.find("\n", pos + 3)`, `limit = len(code) if end_line == -1 else end_line`, and `close = code.find("'", pos + 3, limit)`. If `close == -1`, return `None`; else return `"'\\" + " " * (close - pos - 2) + "'", close + 1` (preserving the leading `\` immediately after `'` for strict idempotence). Zero `while` loop, zero `and`/`or`. | 4 | 1 | 8 |
| `_scan_rust_char` | `(code: str, pos: int) -> tuple[str, int] | None` | Given `code[pos] == "'"`: if `code.startswith("\\", pos + 1)`, delegate to `_scan_rust_escaped_char`; else if `code.startswith("'", pos + 2)` and `code[pos + 1] not in ("'", "\n")`, return `"' '", pos + 3`; else return `None` so lifetimes (`'a`, `'static`, `&'a str`, `'_`) and loop labels pass through untouched. | 4 | 1 | 5 |

### Per-Language Single-Step Dispatchers

| Function | Signature | Responsibility | Est. CC | Est. Nesting | Est. Lines |
|---|---|---|---|---|---|
| `_step_c_like_comment` | `(code: str, pos: int, nested: bool) -> tuple[str, int] | None` | Shared comment matcher for Rust/TS/Go/C: `//` -> `_scan_line_comment`, `/*` -> `_scan_nested_block_comment` (if `nested`) else `_scan_block_comment`, else `None`. | 4 | 1 | 5 |
| `_step_python` | `(code: str, pos: int) -> tuple[str, int] | None` | Match `#` line comment, `"""`/`'''` triple-quoted string, or `"`/`'` string (all with `allow_escape=True`, which also honors Python's `\"` rule in raw strings `r"..."`). | 4 | 1 | 8 |
| `_step_rust` | `(code: str, pos: int) -> tuple[str, int] | None` | Match nested comments via `_step_c_like_comment(..., True)`; if `ch in ("r", "b", "c")`, try `_scan_rust_raw_string`; if `ch == '"'`, `_scan_quoted_literal(..., True)`; if `ch == "'"`, `_scan_rust_char`. | 5 | 1 | 11 |
| `_step_typescript` | `(code: str, pos: int) -> tuple[str, int] | None` | Match non-nested comments via `_step_c_like_comment(..., False)`; if `ch in ('"', "'", "`")`, `_scan_quoted_literal(..., True)`. | 3 | 1 | 7 |
| `_step_go` | `(code: str, pos: int) -> tuple[str, int] | None` | Match non-nested comments via `_step_c_like_comment(..., False)`; if `ch == "`"`, `_scan_quoted_literal(..., False)`; if `ch in ('"', "'")`, `_scan_quoted_literal(..., True)`. | 4 | 1 | 9 |
| `_step_c` | `(code: str, pos: int) -> tuple[str, int] | None` | Match non-nested comments via `_step_c_like_comment(..., False)`; if `ch in ('"', "'")`, `_scan_quoted_literal(..., True)`. | 3 | 1 | 7 |

---

## 3. Invariants & Edge-Case Contracts

1. **Exact Length, Newline & Idempotence Invariants (SPEC-2)**:
   - For every valid `(lang, code)`, `len(blank_code(lang, code)) == len(code)`.
   - `[i for i, c in enumerate(out) if c == "\n"] == [i for i, c in enumerate(code) if c == "\n"]`.
   - Every index `i` satisfies `out[i] == code[i]` or `out[i] == " "`.
   - Strict idempotence: `blank_code(lang, blank_code(lang, code)) == blank_code(lang, code)`.
2. **Delimiter Preservation Rules**:
   - **Comments** (line & block, including `//`, `#`, `/*`, `*/`): 100% blanked to spaces (preserving `\n`).
   - **Normal / Char / Template / Go Raw Literals**: Opening 1-char delimiter and (if terminated) closing 1-char delimiter are preserved verbatim; interior is blanked (preserving `\n`).
   - **Python Triple-Quoted Literals**: Opening 3-char delimiter (`"""` or `'''`) and (if terminated) closing 3-char delimiter are preserved verbatim; interior is blanked (preserving `\n`).
   - **Python Prefixed Strings (`r"..."`, `b"..."`, `f"..."`, `rb'''...'''`)**: Prefix letters are outside quotes and stay verbatim as normal code tokens; quotes and interiors follow Python's escape-aware scanning (`\"` does not close, `\\"` closes, and `r"\"` is unterminated to EOF).
   - **Rust Raw Strings (`r"..."`, `r#"..."#`, `br##"..."##`, `cr#"..."#`)**: Opening delimiter (`<prefix><#*k>"`) and (if terminated) closing delimiter (`"<#*k>`) are preserved verbatim; interior is blanked with zero backslash-escape interpretation. Raw identifiers (`r#type`) and identifier suffixes (`bar"x\"y"`) are NOT treated as raw strings.
   - **Rust Lifetimes vs Char Literals**: Lifetimes/labels (`'a`, `'static`, `&'a str`, `'_`, `'outer:`) fail `_scan_rust_char` and remain verbatim. Single-char literals (`'a'`, `b'x'`) become `' '` / `b' '`. Escaped char literals (`'\n'`, `'\''`, `'\u{1F600}'`) preserve the opening `'\` and closing `'` while blanking the remaining interior (`'\ '`, `'\ '`, `'\        '`), ensuring a second pass still recognizes them as escaped char literals instead of misparsing adjacent punctuation such as `('\n','x')`.
3. **Unterminated Tokens at EOF (SPEC-3)**:
   - Unterminated block comments (nested or non-nested), strings, triple-quoted strings, template literals, and raw strings consume to `len(code)` cleanly without raising or looping.
   - Unterminated Rust escaped char (e.g., `'\` or `'\n` without closing `'`) returns `None` from `_scan_rust_char` so `'` passes through without swallowing subsequent lines.
4. **Input Validation (SPEC-1)**:
   - `normalize_lang` raises `ValueError` for non-`str` or unsupported language names.
   - `blank_code` raises `ValueError` for non-`str` `code` or invalid `lang`.
