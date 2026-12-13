import re

SECTION_RE = r"(?m)^###\s+([^\s#]+)\s*$"
TRAILING_H2_RE = r"(?m)^##\s+"


def split_design_sections(design_text):
    text = design_text or ""
    matches = list(re.finditer(SECTION_RE, text))
    if not matches:
        return {"preamble": text.strip(), "order": [], "sections": {}, "trailing": ""}
    preamble = text[:matches[0].start()].strip()
    order = []
    sections = {}
    trailing = ""
    for i, m in enumerate(matches):
        name = m.group(1)
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chunk = text[m.start():end]
        if i + 1 == len(matches):
            h2 = re.search(TRAILING_H2_RE, chunk)
            if h2:
                trailing = chunk[h2.start():].strip()
                chunk = chunk[:h2.start()]
        sections[name] = chunk.strip()
        if name not in order:
            order.append(name)
    return {"preamble": preamble, "order": order, "sections": sections, "trailing": trailing}


def merge_design_sections(base_text, patch_text, only_fns):
    base = split_design_sections(base_text)
    patch = split_design_sections(patch_text)
    targets = set(only_fns or [])
    blocks = [
        patch["sections"][name]
        if (name in targets and name in patch["sections"])
        else base["sections"][name]
        for name in base["order"]
    ]
    trailing = patch.get("trailing") or base.get("trailing") or ""
    parts = ([base["preamble"]] if base["preamble"] else []) + blocks + ([trailing] if trailing else [])
    if not parts:
        return ""
    return "\n\n".join(parts) + "\n"


pass
