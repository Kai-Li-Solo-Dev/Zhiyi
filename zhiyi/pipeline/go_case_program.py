import re


def clean_spec(raw):
    m = re.search(r'(?:[\w.]+\s*)?"[^"]*"', raw)
    if m is not None:
        return m.group(0)
    return ""


def top_kind(s):
    rules = [(r'package\s', "package"), (r'import\s*\(', "open"), (r'import\s', "import")]
    for pattern, kind in rules:
        if re.match(pattern, s) is not None:
            return kind
    return "type"


def split_types(types_txt):
    types = []
    specs = []
    in_block = False
    buckets = {"import": specs, "type": types}
    for line in types_txt.split("\n"):
        s = line.strip()
        if in_block:
            in_block = not s.startswith(")")
            specs.append(clean_spec(s))
            continue
        kind = top_kind(s)
        in_block = kind == "open"
        values = {"import": clean_spec(s[6:]), "type": line}
        if kind in buckets:
            buckets[kind].append(values[kind])
    return (types, list(filter(None, specs)))


def spec_name(spec):
    m = re.match(r'([\w.]*)\s*"([^"]*)"', spec)
    return m.group(1) or m.group(2).split("/")[-1]


def spec_path(spec):
    return re.search(r'"([^"]*)"', spec).group(1)


def keep_spec(spec, body):
    name = spec_name(spec)
    return name in ("_", ".") or re.search(r"\b" + re.escape(name) + r"\.", body) is not None


def missing_std(body, kept):
    paths = {spec_path(s) for s in kept}
    return ['"' + p + '"' for p in ("sort", "strings", "strconv", "math", "regexp", "slices", "maps") if p not in paths and re.search(r"\b" + p + r"\.", body)]


def import_block(specs):
    uniq = list(dict.fromkeys(specs))
    return "import (\n" + "\n".join("\t" + s for s in uniq) + "\n)"


def case_block(name, idx, case):
    args = ", ".join(str(a) for a in case["參數"])
    want = str(case["預期"])
    n = str(idx)
    lines = [
        "\tfunc() {",
        "\t\tdefer func() {",
        "\t\t\tif r := recover(); r != nil {",
        '\t\t\t\tfmt.Printf("JUDGE1\\t' + n + '\\tfalse\\tpanicked: %v\\n", r)',
        "\t\t\t}",
        "\t\t}()",
        "\t\tgot := " + name + "(" + args + ")",
        "\t\twant := " + want,
        "\t\tok := reflect.DeepEqual(got, want)",
        '\t\tfmt.Printf("JUDGE1\\t' + n + '\\t%v\\t%#v\\n", ok, got)',
        "\t}()",
    ]
    return "\n".join(lines)


def go_program(name, types_txt, front, code, cases):
    types, specs = split_types(types_txt)
    type_text = "\n".join(types)
    body = type_text + "\n" + front + "\n" + code
    kept = [s for s in specs if keep_spec(s, body)]
    imports = import_block(['"fmt"', '"reflect"'] + kept + missing_std(body, kept))
    blocks = [case_block(name, i, c) for i, c in enumerate(cases, 1)]
    main = "func main() {\n" + "\n".join(blocks) + "\n}"
    parts = ["package main", imports, type_text.strip(), front.strip(), code.strip(), main]
    return "\n\n".join(p for p in parts if p) + "\n"
