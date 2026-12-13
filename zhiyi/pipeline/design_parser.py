import re

# Zero-arg markers (compared after lower()).
NO_PARAM_TOKENS = {"", "無", "无", "沒有", "没有", "無參數", "无参数", "none", "void", "no args", "no arguments", "empty"}

# Matching outer wrapper pairs unwrapped by is_no_param_marker.
WRAP_PAIRS = {("(", ")"), ("（", "）"), ("`", "`")}

# Parenthesized note (ASCII or full-width), used outside backticks only.
PAREN_NOTE_RE = r"\([^)]*\)|（[^）]*）"

# Optional numeric list prefix like "1. " or "1、".
NUM_PREFIX_RE = r"^(?:\d+[.、]\s*)?"

# Python identifier.
IDENT_RE = r"[A-Za-z_][A-Za-z0-9_]*"

# Standalone (non-heading) function-name line, used with re.fullmatch.
BARE_NAME_RE = r"(?:\d+[.、]\s*)?`?[A-Za-z_][A-Za-z0-9_]*`?"

# Declared function count.
DECLARED_COUNT_RE = r"函式（\s*(\d+)\s*個"

# Field keys, in check order.
FIELD_KEYS = ("拿到", "交出", "要做的事", "例子", "compare")

# Example-section aliases.
EXAMPLE_ALIAS_EXACT = ("範例：", "範例:", "- 範例：", "- 範例:")
EXAMPLE_ALIAS_PREFIXES = ("範例：", "範例:")

# Lines that reset the current field to None.
RESET_PREFIXES = ("task =", "must_do =", "terms =", "task=", "must_do=", "terms=")

# Fields that accept indented continuation lines.
CONTINUATION_FIELDS = ("要做的事", "例子")

# Description-clause splitter for gets_raw (use with maxsplit=1, flags=re.IGNORECASE).
SIG_SPLIT_RE = r"(?:，\s*(?:包含|含|其中|說明)|,\s*(?:containing|with\s+keys?|where)\b|；)"

# Strict-mode messages; fill with .format(name=...).
MISSING_MSGS_EN = {
    "gets_raw": "Function {name} is missing `- 拿到：` (its parameters)",
    "returns_raw": "Function {name} is missing `- 交出：` (its return value)",
    "todo": "Function {name} is missing `- 要做的事：` (what it does)",
}
MISSING_MSGS_ZH = {
    "gets_raw": "函式 {name} 缺少 `- 拿到：`",
    "returns_raw": "函式 {name} 缺少 `- 交出：`",
    "todo": "函式 {name} 缺少 `- 要做的事：`",
}
NO_FUNCTIONS_MSG_EN = "design.md has no `### <function name>` section"
NO_FUNCTIONS_MSG_ZH = "設計.md 沒有讀到任何 `### <函式名>` 段落"

# Requirement-coverage section headers (case-insensitive substring match).
COV_HEADERS = ("要求對到哪個函式", "requirement coverage", "requirements coverage", "requirement mapping", "requirements mapping", "requirement map", "requirements map")

# One coverage line, used with re.match(COV_LINE_RE, line, re.IGNORECASE).
COV_LINE_RE = r"\s*(?:[-*]\s*)?(?:\[?REQ-?(\d+)\]?|(\d+))\s*(?:（[^）]*）|\([^)]*\))?\s*[：:.、\]]\s*(.*)"


def is_no_param_marker(raw):
    s = (raw or "").strip()
    while len(s) >= 2 and (s[0], s[-1]) in WRAP_PAIRS:
        s = s[1:-1].strip()
    return s.lower() in NO_PARAM_TOKENS


def strip_outer_paren_notes(s):
    trans = {(False, False, "("): 1, (False, False, "（"): 1, (False, True, "("): 1, (False, True, "（"): 1, (False, True, ")"): -1, (False, True, "）"): -1}
    out, in_bt, depth = [], False, 0
    for ch in ("" if s is None else s):
        step = trans.get((in_bt, depth > 0, ch), 0)
        if step:
            depth += step
        elif depth == 0:
            in_bt ^= (ch == "`")
            out.append(ch)
    return "".join(out).strip()


def extract_backticks(s):
    return [p.strip() for p in (s or "").split("`")[1::2] if p.strip()]


def parse_declared_count(text):
    m = re.search(DECLARED_COUNT_RE, text)
    return int(m.group(1)) if m else None


def match_h3_name(s):
    if not s.startswith("### "):
        return None
    name = re.sub(NUM_PREFIX_RE, "", s[4:].strip()).strip("`")
    return name if re.fullmatch(IDENT_RE, name) else None


def next_nonempty_line(lines, i):
    for line in lines[i + 1:]:
        t = line.strip()
        if t:
            return t
    return ""


def match_bare_name(lines, i):
    s = lines[i].strip()
    if not s or re.fullmatch(BARE_NAME_RE, s) is None:
        return None
    if not next_nonempty_line(lines, i).startswith("- 拿到"):
        return None
    return re.sub(NUM_PREFIX_RE, "", s).strip("`")


def find_function_starts(lines):
    starts = []
    for i, line in enumerate(lines):
        name = match_h3_name(line.strip()) or match_bare_name(lines, i)
        if name:
            starts.append((i, name))
    return starts


def block_end(lines, start_i, next_start):
    limit = len(lines) if next_start is None else next_start
    for j in range(start_i + 1, limit):
        if lines[j].startswith("## "):
            return j
    return limit


def match_field_prefix(stripped):
    for k in FIELD_KEYS:
        for prefix in (f"- {k}：", f"- {k}:"):
            if stripped.startswith(prefix):
                return (k, stripped[len(prefix):].strip())
    return None


def alias_example_text(stripped):
    if stripped in EXAMPLE_ALIAS_EXACT:
        return ""
    if not stripped.startswith(EXAMPLE_ALIAS_PREFIXES):
        return None
    sep = "：" if "：" in stripped else ":"
    return stripped.split(sep, 1)[1].strip()


def step_continuation(bline, stripped, cur_field, fields):
    is_bullet = stripped.startswith("- ")
    is_indented = bline.startswith(("  ", "\t"))
    if (cur_field, is_bullet) == ("例子", True):
        fields["例子"].append(stripped[2:].strip())
        return cur_field
    if (cur_field in CONTINUATION_FIELDS, is_indented) == (True, True):
        fields[cur_field].extend([stripped] * bool(stripped))
        return cur_field
    return None if is_bullet else cur_field


def step_line(bline, cur_field, fields):
    stripped = bline.strip()
    hit = match_field_prefix(stripped)
    if hit:
        fields[hit[0]].append(hit[1])
        return hit[0]
    alias = alias_example_text(stripped)
    if alias is not None:
        if alias:
            fields["例子"].append(alias)
        return "例子"
    if stripped.startswith(RESET_PREFIXES):
        return None
    return step_continuation(bline, stripped, cur_field, fields)


def parse_block_fields(block):
    fields = {k: [] for k in FIELD_KEYS}
    cur_field = None
    for bline in block[1:]:
        cur_field = step_line(bline, cur_field, fields)
    return fields


def join_nonempty(items, sep):
    return sep.join(x for x in items if x).strip()


def split_sig_part(gets_raw):
    return re.split(SIG_SPLIT_RE, gets_raw, maxsplit=1, flags=re.IGNORECASE)[0]


def normalize_params(gets_raw):
    if is_no_param_marker(gets_raw):
        return ""
    bt_params = extract_backticks(strip_outer_paren_notes(split_sig_part(gets_raw)))
    return ", ".join(bt_params) if bt_params else gets_raw


def normalize_ret(returns_raw):
    if is_no_param_marker(returns_raw):
        return ""
    bt_ret = extract_backticks(returns_raw)
    return bt_ret[0] if bt_ret else returns_raw


def build_function(name, block):
    fields = parse_block_fields(block)
    gets_raw = join_nonempty(fields["拿到"], " ")
    returns_raw = join_nonempty(fields["交出"], " ")
    todo_raw = join_nonempty(fields["要做的事"], "\n")
    example_raw = join_nonempty(fields["例子"], "\n")
    compare_raw = join_nonempty(fields["compare"], " ")
    return {
        "name": name,
        "params": normalize_params(gets_raw),
        "ret": normalize_ret(returns_raw),
        "gets_raw": gets_raw,
        "returns_raw": returns_raw,
        "todo": todo_raw,
        "example": example_raw,
        "compare": compare_raw,
        "raw_section": "\n".join(block).rstrip("\n"),
    }


def build_functions(lines, starts):
    functions = []
    for idx, (start_i, name) in enumerate(starts):
        next_start = starts[idx + 1][0] if idx + 1 < len(starts) else None
        end_i = block_end(lines, start_i, next_start)
        functions.append(build_function(name, lines[start_i:end_i]))
    return functions


def function_errors(fn, lang):
    msgs = MISSING_MSGS_ZH if lang == "zh-TW" else MISSING_MSGS_EN
    errors = []
    for key in ("gets_raw", "returns_raw", "todo"):
        if not fn[key]:
            errors.append(msgs[key].format(name=fn["name"]))
    return errors


def collect_strict_errors(functions, lang):
    errors = []
    for fn in functions:
        errors.extend(function_errors(fn, lang))
    if not functions:
        errors.append(NO_FUNCTIONS_MSG_ZH if lang == "zh-TW" else NO_FUNCTIONS_MSG_EN)
    return errors


def mentions_coverage_header(s):
    low = s.lower()
    return any(h in low for h in COV_HEADERS)


def match_coverage_line(line):
    m = re.match(COV_LINE_RE, line, re.IGNORECASE)
    if m is None or not m.group(3).strip():
        return None
    return (str(int(m.group(1) or m.group(2))), re.findall(IDENT_RE, m.group(3)))


def parse_coverage(text, lines):
    if not mentions_coverage_header(text):
        return None
    covered = {}
    inside = False
    for line in lines:
        if line.startswith("#"):
            inside = mentions_coverage_header(line)
            continue
        if not inside:
            continue
        hit = match_coverage_line(line)
        if hit:
            covered[hit[0]] = hit[1]
    return covered


def extract_data_flow(lines):
    out = []
    for line in lines:
        if line.startswith("## ") and "函式" in line:
            break
        if line.startswith("# "):
            continue
        if line.strip():
            out.append(line.strip())
    return "\n".join(out).strip()


def parse_design_md(text, strict=False, lang="en"):
    text = text or ""
    lines = text.splitlines()
    starts = find_function_starts(lines)
    functions = build_functions(lines, starts)
    errors = collect_strict_errors(functions, lang) if strict else []
    return {
        "declared_count": parse_declared_count(text),
        "data_flow": extract_data_flow(lines),
        "functions": functions,
        "covered": parse_coverage(text, lines),
        "errors": errors,
    }
