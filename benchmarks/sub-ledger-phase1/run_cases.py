"""Run Zhiyi cases_*.json (group A's own verification) against core/ledger_core.py in the cwd.
Plain Python, no sandbox. Exit code 1 if any case fails. Used as the A-side test command for mutate.py."""
import glob
import json
import sys

sys.path.insert(0, ".")
import core.ledger_core as M  # noqa: E402

bad = 0
for f in sorted(glob.glob("units/ledger_core/cases_*.json")):
    d = json.load(open(f, encoding="utf-8"))
    fn = getattr(M, d["函式"])
    for c in d["題"]:
        want = c["預期"]
        try:
            got = fn(*c["參數"])
            ok = not (isinstance(want, dict) and "丟出" in want) and got == want
        except Exception as e:  # noqa: BLE001
            ok = isinstance(want, dict) and want.get("丟出") == type(e).__name__
        bad += not ok
sys.exit(1 if bad else 0)
