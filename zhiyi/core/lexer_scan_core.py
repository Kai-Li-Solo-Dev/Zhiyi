"""Single-pass lexical scanner that blanks comments and string/char literals."""

from collections.abc import Callable

SUPPORTED_LANGS: frozenset[str] = frozenset(
    {"python", "rust", "typescript", "go", "c"}
)


def _blank_span(text: str) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in text)


def _is_ident_char(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _scan_line_comment(code: str, pos: int) -> tuple[str, int]:
    nl = code.find("\n", pos)
    end = len(code) if nl == -1 else nl
    return " " * (end - pos), end


def _scan_block_comment(code: str, pos: int) -> tuple[str, int]:
    close = code.find("*/", pos + 2)
    end = len(code) if close == -1 else close + 2
    return _blank_span(code[pos:end]), end


def _scan_nested_block_comment(code: str, pos: int) -> tuple[str, int]:
    i = pos + 2
    depth = 1
    n = len(code)
    while i < n and depth > 0:
        if code.startswith("/*", i):
            depth += 1
            i += 2
        elif code.startswith("*/", i):
            depth -= 1
            i += 2
        else:
            i += 1
    return _blank_span(code[pos:i]), i


def _scan_quoted_literal(
    code: str, pos: int, quote: str, allow_escape: bool
) -> tuple[str, int]:
    i = pos + 1
    n = len(code)
    while i < n:
        ch = code[i]
        if allow_escape and ch == "\\":
            i += 2
            continue
        if ch == quote:
            return quote + _blank_span(code[pos + 1 : i]) + quote, i + 1
        i += 1
    return quote + _blank_span(code[pos + 1 : n]), n


def _scan_triple_quoted(code: str, pos: int, delim: str) -> tuple[str, int]:
    i = pos + 3
    n = len(code)
    while i < n:
        if code[i] == "\\":
            i += 2
            continue
        if code.startswith(delim, i):
            return delim + _blank_span(code[pos + 3 : i]) + delim, i + 3
        i += 1
    return delim + _blank_span(code[pos + 3 : n]), n


def _rust_raw_prefix_len(code: str, pos: int) -> int:
    if pos > 0 and _is_ident_char(code[pos - 1]):
        return 0
    if code.startswith(("br", "cr"), pos):
        return 2
    return 1 if code.startswith("r", pos) else 0


def _match_rust_raw_open(code: str, pos: int) -> tuple[int, int] | None:
    prefix_len = _rust_raw_prefix_len(code, pos)
    if prefix_len == 0:
        return None
    i = pos + prefix_len
    while code.startswith("#", i):
        i += 1
    if code.startswith('"', i):
        return i, i - (pos + prefix_len)
    return None


def _scan_rust_raw_string(code: str, pos: int) -> tuple[str, int] | None:
    matched = _match_rust_raw_open(code, pos)
    if matched is None:
        return None
    qidx, hashes = matched
    closing = '"' + "#" * hashes
    close = code.find(closing, qidx + 1)
    if close == -1:
        return code[pos : qidx + 1] + _blank_span(code[qidx + 1 :]), len(code)
    end = close + len(closing)
    return (
        code[pos : qidx + 1] + _blank_span(code[qidx + 1 : close]) + closing,
        end,
    )


def _scan_rust_escaped_char(code: str, pos: int) -> tuple[str, int] | None:
    if code[pos + 2 : pos + 3] in ("", "\n"):
        return None
    end_line = code.find("\n", pos + 3)
    limit = len(code) if end_line == -1 else end_line
    close = code.find("'", pos + 3, limit)
    if close == -1:
        return None
    return "'\\" + " " * (close - pos - 2) + "'", close + 1


def _scan_rust_char(code: str, pos: int) -> tuple[str, int] | None:
    if code.startswith("\\", pos + 1):
        return _scan_rust_escaped_char(code, pos)
    if code.startswith("'", pos + 2) and code[pos + 1] not in ("'", "\n"):
        return "' '", pos + 3
    return None


def _step_c_like_comment(
    code: str, pos: int, nested: bool
) -> tuple[str, int] | None:
    if code.startswith("//", pos):
        return _scan_line_comment(code, pos)
    if code.startswith("/*", pos):
        return (
            _scan_nested_block_comment(code, pos)
            if nested
            else _scan_block_comment(code, pos)
        )
    return None


def _step_python(code: str, pos: int) -> tuple[str, int] | None:
    ch = code[pos]
    if ch == "#":
        return _scan_line_comment(code, pos)
    if code.startswith(('"""', "'''"), pos):
        return _scan_triple_quoted(code, pos, code[pos : pos + 3])
    if ch in ('"', "'"):
        return _scan_quoted_literal(code, pos, ch, True)
    return None


def _step_rust(code: str, pos: int) -> tuple[str, int] | None:
    comment = _step_c_like_comment(code, pos, True)
    if comment is not None:
        return comment
    ch = code[pos]
    if ch in ("r", "b", "c"):
        return _scan_rust_raw_string(code, pos)
    if ch == '"':
        return _scan_quoted_literal(code, pos, '"', True)
    if ch == "'":
        return _scan_rust_char(code, pos)
    return None


def _step_typescript(code: str, pos: int) -> tuple[str, int] | None:
    comment = _step_c_like_comment(code, pos, False)
    if comment is not None:
        return comment
    ch = code[pos]
    if ch in ('"', "'", "`"):
        return _scan_quoted_literal(code, pos, ch, True)
    return None


def _step_go(code: str, pos: int) -> tuple[str, int] | None:
    comment = _step_c_like_comment(code, pos, False)
    if comment is not None:
        return comment
    ch = code[pos]
    if ch == "`":
        return _scan_quoted_literal(code, pos, "`", False)
    if ch in ('"', "'"):
        return _scan_quoted_literal(code, pos, ch, True)
    return None


def _step_c(code: str, pos: int) -> tuple[str, int] | None:
    comment = _step_c_like_comment(code, pos, False)
    if comment is not None:
        return comment
    ch = code[pos]
    if ch in ('"', "'"):
        return _scan_quoted_literal(code, pos, ch, True)
    return None


_LANG_STEPPERS: dict[str, Callable[[str, int], tuple[str, int] | None]] = {
    "python": _step_python,
    "rust": _step_rust,
    "typescript": _step_typescript,
    "go": _step_go,
    "c": _step_c,
}


def normalize_lang(lang: str) -> str:
    if not isinstance(lang, str):
        raise ValueError(f"Language must be a str, got {type(lang).__name__}")
    normalized = lang.strip().lower()
    if normalized not in SUPPORTED_LANGS:
        raise ValueError(f"Unsupported language: {lang!r}")
    return normalized


def blank_code(lang: str, code: str) -> str:
    if not isinstance(code, str):
        raise ValueError(f"Code must be a str, got {type(code).__name__}")
    stepper = _LANG_STEPPERS[normalize_lang(lang)]
    out: list[str] = []
    pos = 0
    n = len(code)
    while pos < n:
        step = stepper(code, pos)
        if step is None:
            out.append(code[pos])
            pos += 1
        else:
            chunk, pos = step
            out.append(chunk)
    return "".join(out)
