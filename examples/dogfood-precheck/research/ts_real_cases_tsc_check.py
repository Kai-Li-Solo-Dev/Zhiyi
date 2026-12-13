# Maintainer check tool (not product code): apply ts_typecheck_program's spec rules to the real example
# TS units and let real tsc judge. Classifies each tsc error by the case it points at.
import json, glob, os, subprocess, sys, re
sys.path.insert(0, os.path.expanduser("~/repos/Zhiyi"))
from zhiyi.pipeline import kp_design
TSC = "/tmp/ztsc/node_modules/.bin/tsc"
tot = {"throw_case": 0, "normal_case": 0, "unit_code": 0}
for unit in sorted(glob.glob(os.path.expanduser("~/repos/Zhiyi/examples/*/units/*"))):
    ts = [p for p in glob.glob(unit + "/*.ts") if not p.endswith("types.ts")]
    if not ts:
        continue
    code = open(ts[0], encoding="utf-8").read()
    fns = {f["name"]: f for f in kp_design.parse_design_md(open(unit + "/design.md", encoding="utf-8").read())["functions"]}
    lines, kinds = [], []
    for cf in sorted(glob.glob(unit + "/cases_*.json")):
        d = json.load(open(cf, encoding="utf-8")); name = d["函式"]; ret = fns.get(name, {}).get("ret", "")
        for c in d["題"]:
            w = c.get("預期"); throw = isinstance(w, dict) and "丟出" in w
            k = len(lines) + 1
            if throw: continue
            lines.append(f"const __zhiyi_got_{k} = {name}({', '.join(json.dumps(a, ensure_ascii=False) for a in c['參數'])});"); kinds.append("throw_case" if throw else "normal_case")
            if not (throw or w is None or ret.strip() in ("", "void")):
                lines.append(f"const __zhiyi_want_{k}: Awaited<ReturnType<typeof {name}>> = {json.dumps(w, ensure_ascii=False)};"); kinds.append("normal_case")
    src = code.strip() + "\n\n" + "\n".join(lines) + "\n"
    base = len(code.strip().splitlines()) + 2
    f = "/tmp/ztscrun/check.ts"; open(f, "w", encoding="utf-8").write(src)
    out = subprocess.run([TSC, "--noEmit", "--strict", "--target", "es2022", "--lib", "es2022", "--module", "esnext", "--skipLibCheck", f], capture_output=True, text=True).stdout
    errs = [l for l in out.splitlines() if re.match(r".*check\.ts\(\d+,\d+\): error", l)]
    counts = {"throw_case": 0, "normal_case": 0, "unit_code": 0}
    for e in errs:
        ln = int(re.search(r"check\.ts\((\d+),", e).group(1))
        counts["unit_code" if ln <= base else kinds[ln - base]] += 1
    for k in tot: tot[k] += counts[k]
    print(os.path.relpath(unit, os.path.expanduser("~/repos/Zhiyi/examples")), "cases:", kinds.count("throw_case"), "throw /", len(lines), "lines | tsc errors:", counts)
    for e in [e for e in errs if int(re.search(r"\((\d+),", e).group(1)) > base and kinds[int(re.search(r"\((\d+),", e).group(1)) - base] == "normal_case"][:2]:
        print("    normal-case error:", e.split("error", 1)[1][:150])
print("TOTAL", tot)
