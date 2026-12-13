import copy

_SPEC_SCHEMA_BODY = {
    "type": "object",
    "properties": {
        "imports": {"type": "string"},
        "functions": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "gets": {"type": "string"},
                    "returns": {"type": "string"},
                    "steps": {"type": "string"},
                    "example": {"type": "string"},
                },
                "required": ["name", "gets", "returns", "steps", "example"],
                "additionalProperties": False,
            },
        },
        "req_map": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "req_id": {"type": "integer"},
                    "fn_names": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["req_id", "fn_names"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["imports", "functions", "req_map"],
    "additionalProperties": False,
}

_CASES_SCHEMA_BODY = {
    "type": "object",
    "properties": {
        "函式": {"type": "string"},
        "題": {
            "type": "array",
            "minItems": 2,
            "items": {
                "type": "object",
                "properties": {
                    "名字": {"type": "string"},
                    "參數": {"type": "array"},
                    "預期": {},
                    "reqs": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["名字", "參數", "預期", "reqs"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["函式", "題"],
    "additionalProperties": False,
}


def render_design_md(unit_name, spec_obj, total_reqs):
    parts = []
    parts.append("# " + unit_name)
    parts.append("")
    parts.append("## imports")
    parts.append(spec_obj.get("imports", ""))
    parts.append("")
    parts.append("## functions")
    for fn in spec_obj.get("functions", []):
        parts.append("### " + fn["name"])
        parts.append("- 拿到：" + fn["gets"])
        parts.append("- 交出：" + fn["returns"])
        parts.append("- 要做的事：" + fn["steps"])
        if fn.get("example"):
            parts.append("- 例子：" + fn["example"])
        parts.append("")
    parts.append("## 要求對到哪個函式")
    covered = set()
    for item in spec_obj.get("req_map", []):
        names = item.get("fn_names", [])
        parts.append("- " + str(item["req_id"]) + "：" + ",".join(names))
        if names:
            covered.add(item["req_id"])
    missing = [i for i in range(1, total_reqs + 1) if i not in covered]
    return ("\n".join(parts), missing)


def pending_case_fns(all_fns, existing_valid_fns):
    done = set(existing_valid_fns)
    seen = set()
    result = []

    for name in all_fns:
        if name in done or name in seen:
            continue
        seen.add(name)
        result.append(name)

    return result


def spec_schema(strict):
    return {
        "name": "unit_spec",
        "strict": strict,
        "schema": copy.deepcopy(_SPEC_SCHEMA_BODY),
    }


def cases_schema(strict):
    return {
        "name": "fn_cases",
        "strict": strict,
        "schema": copy.deepcopy(_CASES_SCHEMA_BODY),
    }


"""arch_structured: E4B structured Architect helpers."""
