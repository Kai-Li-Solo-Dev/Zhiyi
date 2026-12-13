"""工作箱裡跑的那一半（臨時，2026-11-09）

做什麼：在工作箱裡載入程式、跑每個輸入，回實際結果。由 箱子.py 用 python3 -c 在 JUDGE 目錄裡跑。
原意：同 箱子.py：kai 11/09「the tool should be used in the same sandbox as both my local AI is working… make the real sandbox as real as normal working environment」。
不做什麼：沒有預期、不判對錯。
誰用：箱子.py（人和 Bolt 都不直接跑）。

stdin：{"code", "func", "front", "inputs", "env", "env_change", "look", "command"}
  command：指令列考法（考 main 用，11/13 kai Y，臨時）：{"argv": 這題打的指令, "now": 固定時間, "stdin": 字}，各自有才換（sys.argv、datetime 換成只交那個時間的替身、sys.stdin，11/14 加 stdin），func 不給參數叫一次
  look：跑完要看的檔（從 judge 資料夾算的路徑）；有的話每筆多一格 "files"：{路徑: 檔案的字，不在就是 null}（11/13 kai Y：會寫檔的 def（save_all）也要考得了，臨時）
  env：舊實驗環境名（已於 #15 第 1 階段移除，現在不放任何東西）；env_change：跑之前要換掉的名字（例 {"result": null}，測「result 壞了」）
stdout 最後一行：{"load_printed": 載入時印的, "runs": [每個輸入一筆]}；每筆是 {"returned": repr, "printed"} 或 {"raised": 類別名, "mro", "msg", "where", "printed"}；
  code 讀不進來，runs 只有一筆 {"load": …}
跟真的檔一樣：result 在載入它的 code 之前就有了（它在最外層直接呼叫也可以）；它印的東西照實回（kai 11/09：工具要像真的環境）。
載入以後再把環境的名字放回真的一次（它自己寫了 result 也沒關係，跑的一定是真的），再套 env_change。
"""
import contextlib
import io
import json
import sys
import traceback

NAME = "<your code>"
job = json.load(sys.stdin)
real_stdout = sys.stdout


def env(name):
    """Names to preload before the code runs. The old experiment environments (pack_format, question_producer,
    md_hook, bolt_lines, 系統檢查 … from the author's 實驗/ folder) were removed in refactor phase 1 (#15);
    the current pipeline passes no env, so this returns nothing."""
    return {}


def where(e):
    """錯在它的 code 第幾行；錯在別的函式裡（例 result）就說它的哪一行叫了誰。"""
    frames = traceback.extract_tb(e.__traceback__)
    mine = [f for f in frames if f.filename == NAME]
    if not mine:
        return ""
    last, line = frames[-1], mine[-1]
    text = job["code"].splitlines()[line.lineno - 1].strip()
    return f"line {line.lineno} of your code: {text}" if line is last else f"line {line.lineno} of your code called {last.name}, which raised it"


def raised(e):
    return {"raised": type(e).__name__, "mro": [c.__name__ for c in type(e).__mro__], "msg": str(e), "where": where(e)}


def done(load_printed, runs):
    print(json.dumps({"load_printed": load_printed, "runs": runs}, ensure_ascii=False), file=real_stdout)
    sys.exit()


ns = dict(env(job.get("env")))
exec("\n".join(job.get("imports") or []), ns)   # 檔案本來就有的 import，另外跑，code 的行號不錯開
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        exec(compile(job["code"], NAME, "exec"), ns)
except Exception as e:
    done(buf.getvalue(), [{"load": raised(e)}])
ns.update(env(job.get("env")))
ns.update(job.get("env_change") or {})
command = job.get("command")   # 指令列考法（11/13 kai Y，臨時）：考 main——sys.argv 換成這題的指令，datetime 換成只交固定時間的替身，叫 main() 不給參數
if command and "now" in command:
    import datetime as _datetime
    fixed = _datetime.datetime.fromisoformat(command["now"])
    class FixedClock:
        @staticmethod
        def now():
            return fixed
    ns["datetime"] = FixedClock
if command and "argv" in command:
    sys.argv = command["argv"]
if command and "stdin" in command:   # 11/14 加（md_hook 的 main 讀 sys.stdin）：換成這題的字；argv、now、stdin 各自有才換
    sys.stdin = io.StringIO(command["stdin"])


def look():
    """跑完以後 look 列的每個檔：在就回它的字，不在回 None。"""
    import pathlib
    return {p: pathlib.Path(p).read_text(encoding="utf-8") if pathlib.Path(p).exists() else None for p in job.get("look") or []}


runs = []
for x in job["inputs"]:
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            got = ns[job["func"]]() if command else ns[job["func"]](*job["front"], x)
        runs.append({"returned": repr(got), "printed": out.getvalue()})
    except Exception as e:
        runs.append(dict(raised(e), printed=out.getvalue()))
    if job.get("look"):
        runs[-1]["files"] = look()
done(buf.getvalue(), runs)
