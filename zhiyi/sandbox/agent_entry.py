"""入口（臨時，11/17 Opus 寫；設計在 實驗/py/入口/：原文.txt、目的.txt、格式.txt）

原意：kai 11/17「what kind of command tool can provide to our local AI」「make the tool we want to provide to the local AI be more natural」
  「A and B is together」——照 Bolt 訓練時的樣子（本機模型候選.md 習慣 14～16）：一個工作資料夾、README、現成的檔，加一個能下指令的 execute_bash。
做什麼：
  - workspace：每份跑次開一個新的空資料夾（/tmp/入口/<標籤>），有舊的先清掉。
  - readme、examples_file：照 入口樣板/ 的固定字，只把 def 名字、must_do 的例子填進去。
    11/21 kai Y：工作資料夾回到成功那幾支（md_input、plan_check）的樣子——函式的檔、examples.py、README 三樣；
    11/19～11/20 加的 _examples_data.py、already_here.py、抄進來的檔、工作箱看得到 judge 都拿掉（同一個 def 開場 774 字元變 2,233）。
  - execute_bash：在工作箱裡跑一行指令，資料夾可寫、會留著；其他唯讀、沒網路、家目錄看不到；記憶體、/tmp、單一檔案、時間、印出的長度都有上限，超過照實說。
  - record：每一次指令記一行（給 Opus 看它用了什麼）。
  - keep：跑完把資料夾抄進 stages/<標籤>/工作資料夾/，再刪暫存的。
不做什麼：不判斷對錯（系統檢查照舊在 stage_run）；不給答案；不叫 Bolt 一定要用。只在 stage_run --entry 時用。
誰用：stage_run（--entry）。
"""
import ast
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "入口樣板"
ROOT = Path("/tmp/入口")
HOME = Path.home()
from zhiyi.sandbox.box import SECRET, hide_args   # 跟 箱子.py 同一份（11/19：原本抄一份 SECRET；HIDE 也照那份；11/20 搬家前路徑的捷徑也是）
MEMORY = 2 * 1024 ** 3      # 一次指令最多用 2GB 記憶體（li-dev 的 32GB 跟 Bolt 共用）
TMP_SIZE = 256 * 1024 ** 2  # /tmp 放在記憶體裡，最多 256MB
FILE_SIZE = 50 * 1024 ** 2  # 單一檔案最多 50MB
SECONDS = 30                # 一次指令最多 30 秒
PRINT_LIMIT = 8000          # 印出來的字最多給 8000 字

TOOL = {"type": "function", "function": {
    "name": "execute_bash",
    "description": ("Run one bash command in your work folder (it is the current folder). "
                    "README.md lists the files here; files you make here stay until the job ends. "   # 資料夾有哪些檔只在 README 說（有外面東西的 def 沒有 examples.py）
                    "Each command starts a new shell, so cd and variables do not carry over, and /tmp is empty again: keep files in your work folder. "
                    "python3 is there; there is no network."),   # /tmp 那句 11/18 kai Y（jm3-c 寫進 /tmp，下一個指令就不見）
    "parameters": {"type": "object", "properties": {"command": {"type": "string", "description": "the bash command to run"}},
                   "required": ["command"]}}}


def workspace(tag):
    """這份跑次的工作資料夾：有舊的先整個刪掉，再開一個空的。"""
    folder = ROOT / tag
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return folder


def readme(def_name, outside=False):
    """README.md 的字：樣板裡的 DEFNAME 換成 def 名字。
    outside＝這個 def 要用外面的東西（prompt 有「not in your file」那一段）：外面的名字只有系統檢查有、工作資料夾沒有，
    在這裡跑什麼都是 NameError，所以不放 examples.py，README 照實說（README_外面.md）。
    11/21 followed 八場：Flint 自己下的 30 個指令裡 11 次到資料夾外面找、10 次跑 examples.py 或自己寫的程式撞到 NameError、還自己寫假的 what_is_in；
    給它一個能跑的地方、要用的東西卻不在，是我們給的資訊在誤導它。"""
    text = (SAMPLES / ("README_外面.md" if outside else "README.md")).read_text(encoding="utf-8")
    return text.replace("DEFNAME", def_name)


def examples_file(def_name, examples, answers):
    """examples.py 的字：樣板裡的 DEFNAME 換成 def 名字，EXAMPLEDATA 換成 [(輸入, 答案的值), …]，STOPDATA 換成 [(輸入, must_do 寫的字), …]。
    11/23 kai Y：答案存成真的值，不存成字。原本存「must_do 寫的那段字」，答案是字串時那段字的開頭就是一個引號；
    Flint 直接讀這行資料，把引號當成答案的一部分寫進去（j1-example_line-1123-162925-1 沒交出 610 秒；-180500-1 沒交出 577 秒；
    同一份 prompt 過的兩次是 178 秒和 421 秒）。表示法錯了：值就存成值。
    must_do 寫的不是一個 Python 的值（例 stop: "…"，要函式停下來）另外放一串，照原本的字。"""
    values = []
    stops = []
    for inputs, answer in zip(examples, answers):
        try:
            values.append((tuple(inputs), ast.literal_eval(answer)))
        except (ValueError, SyntaxError):
            stops.append((tuple(inputs), answer))
    text = (SAMPLES / "examples.py").read_text(encoding="utf-8")
    text = text.replace("DEFNAME", def_name)
    text = text.replace("EXAMPLEDATA", repr(values))
    text = text.replace("STOPDATA", repr(stops))
    return text


def env_names(env):
    """考試環境「環境」那個名字對到的 py（例 系統檢查、plan_check）最上層的名字和值；沒有那支 py 就是空的（跟 箱子_inner.env 拿的同一份）。"""
    if not (HERE.parent / f"{env}.py").exists():
        return {}
    module = importlib.import_module(env)
    return vars(module)


def is_value(value):
    """寫得成 Python 的值、讀回來一樣的（字、數字、list、dict 這些資料）。"""
    try:
        return ast.literal_eval(repr(value)) == value
    except (ValueError, SyntaxError):
        return False


def rustup_home_args():
    """rustup 裝的 Rust：~/.cargo/bin/rustc 只是轉接程式，真正的編譯器在 RUSTUP_HOME（預設 ~/.rustup）。
    家目錄在沙盒裡被蓋掉，所以要把它也唯讀接回去，不然 rustc 在沙盒裡只會說「run 'rustup default stable'」
    （12/10 #30：GitHub CI 和大多數用 rustup 的機器都是這樣；系統套件裝的 /usr/bin/rustc 沒有這個問題）。"""
    import shutil
    if shutil.which("rustc") is None:
        return []
    home = Path(os.environ.get("RUSTUP_HOME") or (HOME / ".rustup"))
    return ["--ro-bind", str(home), str(home)] if home.is_dir() else []


def box_args(folder, command):
    """bwrap 的設定：跟 箱子.py 一樣整台唯讀、蓋掉家目錄、/run 和 箱子.HIDE、沒網路、清掉像金鑰的環境變數；
    不一樣的：工作資料夾真的掛進去（可寫、會留著）、/tmp 有大小上限、用 prlimit 限記憶體和單一檔案大小、跑的是 bash。"""
    env = []
    for k, v in os.environ.items():
        if not SECRET.search(k):
            env += ["--setenv", k, v]
    args = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"] + env
    args += ["--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
             "--size", str(TMP_SIZE), "--tmpfs", "/tmp", "--tmpfs", "/run", "--tmpfs", str(HOME)] + hide_args()
    local = HOME / ".local" / "lib"
    if local.exists():
        args += ["--ro-bind", str(local), str(local)]
    import shutil
    seen_roots = set()
    for tool_name in ("node", "go", "rustc"):
        tbin = shutil.which(tool_name)
        if tbin:
            for cand in (Path(tbin).parent.parent, Path(tbin).resolve().parent.parent):
                s = str(cand)
                if s not in seen_roots and cand.is_dir() and (s.startswith("/opt/") or s.startswith(str(HOME) + "/")):
                    seen_roots.add(s)
                    args += ["--ro-bind", s, s]
    args += rustup_home_args()
    args += ["--bind", str(folder), str(folder), "--chdir", str(folder)]
    args += ["prlimit", f"--as={MEMORY}", f"--fsize={FILE_SIZE}", "--", "bash", "-c", command]
    return args


BWRAP_MISSING = (
    "bwrap (bubblewrap) not found: KP2a precheck and KP3/KP4 run every case inside a bwrap sandbox, "
    "and Zhiyi will not run them unsandboxed. Install bubblewrap (`sudo apt install bubblewrap` or "
    "`sudo pacman -S bubblewrap`); on macOS or Windows use Linux or WSL2. Check with `zhiyi doctor`."
)


def execute_bash(command, folder):
    """跑一行指令，回 (給 Bolt 的字, 給紀錄的事實)。沒有 bwrap 就停（ValueError），不在沙盒外跑。"""
    if not command.strip():
        return "the command is empty", {"結束碼": None, "印出字數": 0, "切掉": False, "秒": 0}
    if shutil.which("bwrap") is None:
        raise ValueError(BWRAP_MISSING)
    start = time.time()
    try:
        p = subprocess.run(box_args(folder, command), capture_output=True, text=True, timeout=SECONDS)
        printed = p.stdout + p.stderr
        code = p.returncode
        timed_out = False
    except subprocess.TimeoutExpired as e:
        printed = (e.stdout or "") + (e.stderr or "")
        if isinstance(printed, bytes):
            printed = printed.decode("utf-8", errors="replace")
        code = None
        timed_out = True
    secs = round(time.time() - start, 1)
    total = len(printed)
    cut = total > PRINT_LIMIT
    text = printed[:PRINT_LIMIT]
    if cut:
        text += f"\n(the command printed {total} characters; only the first {PRINT_LIMIT} are shown)"
    if timed_out:
        text += f"\n(stopped: the command ran longer than {SECONDS} seconds)"
    elif code not in (0, None):
        text += f"\n(exit code {code})"
    if not text.strip():
        text = "(the command printed nothing)"
    return text, {"結束碼": code, "印出字數": total, "切掉": cut, "秒": secs, "超時": timed_out}


def record(path, row):
    """紀錄檔最後加一行（JSON，中文照原樣）。"""
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def keep(folder, stage_dir):
    """跑完：把工作資料夾整個抄進 stages/<標籤>/工作資料夾/，再刪暫存的。"""
    target = Path(stage_dir) / "工作資料夾"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(folder, target)
    shutil.rmtree(folder)
    return target
