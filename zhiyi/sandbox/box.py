"""工作箱（臨時，2026-11-09）

做什麼：照程式真的工作的地方搬一份箱子，給 Bolt 那幾段的工具跑程式（run_code、跑假例子、範圍檢查、驗方法 共用）。
原意：kai 11/09「the tool should be used in the same sandbox as both my local AI is working… make the real sandbox as real as normal working environment」。
不做什麼：不是另做一個限制版；不知道對錯（預期只在用它的工具那邊）；不是 `box.sh`（那是 judge_run 考 System One 的正式箱子，見 `沙盒.md`）。
誰用：上面那幾支工具（人和 Bolt 都不直接跑）。

箱子裡有什麼：
  - 整台的檔案照常看得到（唯讀），平常的 python3 和套件（含 ~/.local 的），工作目錄就是 judge 資料夾（JUDGE，真的位置）
  - judge 整個在，路徑一樣、可以寫，但寫的是複本，跑完就丟（真的檔、記錄不會被動到）
  - 選配的舊路徑捷徑（透過 ZHIYI_OLD_JUDGE_SYMLINKS 環境變數指定）在箱子裡也能補回（old_path_args）
拿掉的只有會出事的：家目錄其他東西（~/.bashrc 有金鑰）、/run（各種 socket）、HIDE 那幾個（/var 的系統紀錄、別的程式的暫存，11/19）、名字像金鑰的環境變數、往外的網路。
"""
import ast
import json
import os
import re
import subprocess
from pathlib import Path

JUDGE = Path(__file__).resolve().parents[1]   # the harness code folder (was tools/ before #15; now the zhiyi package)
HOME = Path.home()
INNER = Path(__file__).with_name("box_inner.py").read_text(encoding="utf-8")
SECRET = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|AUTH|CREDENTIAL|SSH_|GPG_|DBUS|XDG_RUNTIME", re.I)
HIDE = [p for p in ("/var", "/opt", "/srv", "/mnt", "/media", "/root", "/boot", "/swap") if Path(p).exists()]   # 蓋成空的：系統紀錄、別的程式的暫存不給看（11/19 kai Y：sc-fl-e 卡住時 grep -r 整個根目錄，翻到 /var/log/journal、/var/tmp/pytest-of-kai）；python 用的 /usr、/etc 照留


def hide_args():
    """HIDE 每一個蓋成空的 tmpfs（入口 的工作箱也用這一份）。"""
    out = []
    for p in HIDE:
        out += ["--tmpfs", p]
    return out


OLD_JUDGE = [Path(p).expanduser() for p in os.environ.get("ZHIYI_OLD_JUDGE_SYMLINKS", "").split(os.pathsep) if p.strip()]


def old_path_args():
    """搬家前的路徑在箱子裡也通：家目錄整個被蓋掉，捷徑跟著不見，照外面的樣子補回來（只補真的是指到 JUDGE 的捷徑）。
    考試的箱子和 入口 的工作箱都用這一份（11/20 kai Y：只有工作箱補了、考試的箱子沒補，read_transcript 的假例子寫舊路徑，11/19 搬家後 4/4 變 0/4，沒人看到）。"""
    out = []
    for old in OLD_JUDGE:
        if old.is_symlink() and old.resolve() == JUDGE:
            out += ["--dir", str(old.parent), "--symlink", str(JUDGE), str(old)]
    return out


def box_args():
    """bwrap 的設定：整台唯讀 → 蓋掉家目錄和 /run → 放回平常的 python 套件 → judge 資料夾用複本（可寫、跑完丟）。"""
    env = [a for k, v in os.environ.items() if not SECRET.search(k) for a in ("--setenv", k, v)]
    local = HOME / ".local" / "lib"
    return (["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", *env,
             "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run",
             "--tmpfs", str(HOME)] + hide_args()
            + (["--ro-bind", str(local), str(local)] if local.exists() else [])
            + ["--overlay-src", str(JUDGE), "--tmp-overlay", str(JUDGE)] + old_path_args()
            + ["--chdir", str(JUDGE), "python3", "-c", INNER])


def run_full(code, func, front, inputs, env=None, env_change=None, timeout=10, imports=(), look=(), command=None):
    """每個輸入跑一次，回 (載入時印的字, 每個輸入一筆的 list)。每筆是箱子回的 dict；回傳值另外放 "value"（照 repr 還原，還原不了就沒有這格）。
    imports：檔案本來就有的 import，在 code 之前另外跑，code 的行號不會錯開。
    look：跑完要看的檔（從 judge 資料夾算的路徑），每筆多一格 "files"（11/13 kai Y，會寫檔的 def 用；同一個箱子裡的輸入會互相影響，要每題各跑一次就一題叫一次）。
    command：指令列考法（11/13 kai Y，考 main 用，臨時）：{"argv": [...], "now": "..."}，箱子換掉 sys.argv、datetime，func 不給參數叫一次（inputs 給一個 None）。
    時間到回 ("", [{"stopped": 秒數}])；箱子沒輸出回 ("", [{"broken": stderr 最後一段}])。"""
    job = json.dumps({"code": code, "func": func, "front": list(front), "inputs": list(inputs),
                      "env": env, "env_change": env_change, "imports": list(imports), "look": list(look),
                      "command": command}, ensure_ascii=False)
    try:
        p = subprocess.run(box_args(), input=job, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return "", [{
            "broken": (
                "bwrap (bubblewrap) not found — required for sandboxed KP2a/KP3/KP4 execution on Linux "
                "(install `bubblewrap`, or run in WSL2/Linux on macOS/Windows)"
            )
        }]
    except subprocess.TimeoutExpired:
        return "", [{"stopped": timeout}]
    lines = p.stdout.strip().splitlines()
    if not lines:
        return "", [{"broken": p.stderr.strip()[-300:]}]
    out = json.loads(lines[-1])
    for r in out["runs"]:
        if "returned" in r:
            try:
                r["value"] = ast.literal_eval(r["returned"])
            except (ValueError, SyntaxError):
                pass
    return out["load_printed"], out["runs"]


def run(code, func, front, inputs, **kw):
    """同 run_full，只回每個輸入一筆的 list（跑假例子、範圍檢查用；它們不看印出來的字）。"""
    return run_full(code, func, front, inputs, **kw)[1]


def say(r):
    """一筆結果寫成一句英文（給 Bolt 看）；它印了東西就照實附上。"""
    printed = r.get("printed")
    tail = f"\n  printed:\n{printed.rstrip()}" if printed else ""
    if "returned" in r:
        return f"returned {r['returned']}{tail}"
    if "load" in r:
        e = r["load"]
        return f"your code did not load: {e['raised']}: {e['msg']}" + (f" ({e['where']})" if e["where"] else "")
    if "stopped" in r:
        return f"stopped: took longer than {r['stopped']} seconds"
    if "broken" in r:
        return f"the sandbox gave no output: {r['broken']}"
    return f"raised {r['raised']}: {r['msg']}" + (f" ({r['where']})" if r["where"] else "") + tail
