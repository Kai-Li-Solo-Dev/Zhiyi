import re
import graphlib

from zhiyi.config import msg

_KEY_EN = {"參考": "Reference", "現在": "Current", "合我們需要": "Target", "拆成的單元": "Units"}

PLACEHOLDER_SMAP_MARKERS = (
    "Describe a well-built peer product's layering",
    "請填寫一個成熟同類產品的結構拆法",
)

REQUIRED_SECTIONS = (
    ("參考", ("參考", "reference"), "1. Reference Structure / 參考的結構"),
    ("現在", ("現在", "current"), "2. Current Structure / 現在的結構"),
    ("合我們需要", ("合我們需要", "target", "desired"), "3. Target Structure / 合我們需要的結構"),
    ("拆成的單元", ("拆成的單元", "units", "modules"), "4. Units / 拆成的單元"),
)

UNREAD_CHECK_KEYS = ("參考", "現在")

UNREAD_MARKERS = ("沒讀", "TODO: unread")

UNIT_ROW_RE = re.compile(
    r"^(?:\d+[.、]|[-*])\s*`?([A-Za-z0-9_\u4e00-\u9fff-]+)`?\s*[(（]([^)）]*)[)）]\s*[:：]\s*(.*)$"
)

DEP_KEY_RE = re.compile(r"依賴|dep", re.IGNORECASE)

NONE_DEP_TOKENS = ("無", "沒有", "none", "-")

DEP_SKIP_TOKENS = ("", "無", "沒有", "none", "-")

EMPTY_UNITS_ERROR = "結構圖.md / structure_map.md「拆成的單元 / Units」沒有讀到任何標準單元列（格式：`1. <unit> (lang: python | deps: none): responsibility`）"
EMPTY_UNITS_ERROR_EN = ("structure_map.md: no standard unit line found under \"Units\" "
                        "(format: `1. <unit> (lang: python | deps: none): responsibility`)")


def find_placeholder_marker(text):
    for marker in PLACEHOLDER_SMAP_MARKERS:
        if marker in text:
            return marker
    return None


def split_h2_sections(text):
    sections = {}
    chunks = re.split(r"(?m)^## ", text)
    for chunk in chunks[1:]:
        title, _, body = chunk.partition("\n")
        sections[title.strip()] = body.strip()
    return sections


def match_required_sections(sections):
    matched = {}
    errors = []
    for key, keywords, label in REQUIRED_SECTIONS:
        pat = "|".join(re.escape(k) for k in keywords)
        title = next((t for t in sections if re.search(pat, t.lower())), None)
        body = sections.get(title, "").strip()
        if not body:
            errors.append(msg("structure_map.md: the section \"## {}\" is missing or empty", "結構圖.md / structure_map.md 缺少或空白段落：「## {}」").format(
                msg(label.split(" / ")[0], label), label))
        else:
            matched[key] = body
    return {"matched": matched, "errors": errors}


def unread_errors(matched):
    return [
        msg("structure_map.md: the \"{}\" section is still marked unread; read it before starting",
            "結構圖.md「{}」段落仍含「沒讀」，必須實際讀過才能開工").format(msg(_KEY_EN.get(key, key), key))
        for key in UNREAD_CHECK_KEYS
        if key in matched and any(m in matched[key] for m in UNREAD_MARKERS)
    ]


def placeholder_errors(text):
    marker = find_placeholder_marker(text)
    if marker is None:
        return []
    return [f"structure_map.md still contains unedited placeholder ({marker!r}); follow `zhiyi skill structure-map` (skills/structure-map/SKILL.md)"]


def parse_meta_deps(meta):
    deps = []
    for seg in re.split(r"[｜|；;]", meta):
        if not DEP_KEY_RE.search(seg):
            continue
        rhs = "".join(re.split(r"[:：]", seg, maxsplit=1)[1:])
        deps += [name for name in (tok.strip("` ") for tok in re.split(r"[、,，\s]+", rhs)) if name.lower() not in DEP_SKIP_TOKENS]
    return deps


def parse_unit_line(line):
    m = UNIT_ROW_RE.match(line.strip())
    if m is None:
        return None
    meta = m.group(2).strip()
    desc = m.group(3).strip()
    if not desc:
        return None
    deps = parse_meta_deps(meta)
    return {"name": m.group(1), "meta": meta, "deps": deps, "desc": desc}


def parse_units_section(body):
    return [unit for line in body.split("\n") if line.strip() if (unit := parse_unit_line(line)) is not None]


def duplicate_name_errors(units):
    names = [u["name"] for u in units]
    return [msg("structure_map.md: duplicate unit name \"{}\"", "結構圖.md 單元名稱重複：「{}」").format(name)
            for name in dict.fromkeys(names) if names.count(name) > 1]


def unknown_dep_errors(units):
    declared = {u["name"] for u in units}
    return [msg("structure_map.md: unit \"{}\" depends on an unknown unit \"{}\"", "結構圖.md 單元「{}」依賴未知的單元「{}」").format(u["name"], d)
            for u in units for d in u["deps"] if d not in declared]


def cycle_errors(units):
    declared = {u["name"] for u in units}
    graph = {u["name"]: [d for d in u["deps"] if d in declared] for u in units}
    try:
        graphlib.TopologicalSorter(graph).prepare()
    except graphlib.CycleError as exc:
        return [msg("structure_map.md: the unit dependencies form a cycle (involving \"{}\")", "結構圖.md 單元依賴出現循環（涉及「{}」）").format(exc.args[1][0])]
    return []


def validate_unit_deps(units):
    return duplicate_name_errors(units) + unknown_dep_errors(units) + cycle_errors(units)


def parse_structure_map(text):
    req = match_required_sections(split_h2_sections(text))
    matched = req["matched"]
    errors = list(req["errors"])
    errors += unread_errors(matched)
    units = parse_units_section(matched["拆成的單元"]) if "拆成的單元" in matched else []
    if "拆成的單元" in matched and not units:
        errors.append(msg(EMPTY_UNITS_ERROR_EN, EMPTY_UNITS_ERROR))
    errors += validate_unit_deps(units)
    return {"sections": matched, "units": units, "errors": errors}
