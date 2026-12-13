"""Run Zhiyi cases_*.json for one Python unit against a given module file. Exit 1 on any failure.
Usage: run_cases_generic.py <module.py> <units/<unit> dir>"""
import glob, importlib.util, json, sys
spec = importlib.util.spec_from_file_location("m", sys.argv[1]); M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
bad = 0
for f in sorted(glob.glob(sys.argv[2] + "/cases_*.json")):
    d = json.load(open(f, encoding="utf-8")); fn = getattr(M, d["函式"])
    for c in d["題"]:
        want = c["預期"]
        try:
            got = fn(*c["參數"]); ok = not (isinstance(want, dict) and "丟出" in want) and got == want
        except Exception as e:  # noqa: BLE001
            ok = isinstance(want, dict) and want.get("丟出") == type(e).__name__
        bad += not ok
sys.exit(1 if bad else 0)
