import json
import os


def last_runs(py_dir: str) -> list:
    path = os.path.join(py_dir, "場.jsonl")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    order = []
    latest = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        name = obj["函式"]
        run = obj["場"]
        if name not in latest:
            order.append(name)
        latest[name] = run

    return [{"function": name, "run": latest[name]} for name in order]


def read_code(stages_dir, run):
    chain_name = run.rsplit("-", 1)[0]
    chain_path = os.path.join(stages_dir, chain_name, "寫_chain.json")
    with open(chain_path, encoding="utf-8") as f:
        chain = json.load(f)
    lookup = {row["標籤"]: row["狀態"] for row in chain["def"]}

    if lookup.get(run) != "全過":
        return {"code": "", "imports": [], "reason": "not passed"}

    code_path = os.path.join(stages_dir, run, "寫_code.py")
    with open(code_path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    imports = [line for line in lines if line.startswith(("import ", "from "))]
    code = "\n".join(line for line in lines if not line.startswith(("import ", "from "))).strip()

    if not code:
        return {"code": "", "imports": [], "reason": "no code"}

    return {"code": code, "imports": imports, "reason": ""}


def main(argv):
    py_dir, stages_dir, out_path = argv[1], argv[2], argv[3]
    with open(os.path.join(py_dir, "import.txt"), encoding="utf-8") as f:
        base_head = f.read().rstrip()
    base_set = {l.strip() for l in base_head.splitlines() if l.strip()}
    extra_imports, codes, placed, skipped = [], [], [], []
    for item in last_runs(py_dir):
        r = read_code(stages_dir, item["run"])
        if r["reason"] == "":
            codes.append(r["code"])
            placed.append(item["function"])
            extra_imports += r["imports"]
        else:
            skipped.append({"function": item["function"], "reason": r["reason"]})
    dedup_extra = [l for l in dict.fromkeys(extra_imports) if l.strip() and l.strip() not in base_set]
    head = "\n".join(([base_head] if base_head else []) + dedup_extra)
    blocks = [head] + codes + argv[4:5]
    text = "\n\n\n".join([b for b in blocks if b]) + "\n"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    facts = {"written": out_path, "placed": placed, "skipped": skipped}
    print(json.dumps(facts, ensure_ascii=False))
    return facts


if __name__ == "__main__":
    import sys
    main(sys.argv)
