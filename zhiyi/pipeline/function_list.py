"""函式清單：一支 py 有哪幾個函式，第一次看到就記下來；之後 設計.md 裡的函式跟記下的不一樣，就不收、印法。（kai 11/23 Y）

做什麼：讀一支 py 的資料夾裡的 設計.md，找出函式的名字（名字自己一行、下一行是「- 拿到」，照 例子_condition_label.md 的排法）。
  還沒記過這支 py：把名字記下來（記在外面的 紀錄/judge1函式清單/，不在 agent 工作的資料夾裡）。
  記過了：跟現在 設計.md 裡的名字比，多了、少了、改名了都不收，印那條法（LAW）。
  有給「要送的函式」：它不在記下的清單裡也不收。
原意：kai 11/23——agent 的 prompt 一失敗就想把函式拆成兩個，但那是表示法錯了。擋在 agent 拆得成的那一個點（改函式清單），當成法、印出來。
不做什麼：不看函式的定義寫得好不好；拿到、交出、要做的事、例子怎麼改都不管（那正是重新定義）。法的字放在這支的 LAW；judge1.0/做一支py.md 寫著同一句，測試確認兩邊一致。
誰用：送.sh 每次送之前叫；一支 py 的報告（harness py）讀它記的清單。
用法：python3 -m zhiyi.pipeline.function_list <py 的資料夾> [要送的函式]      收：結束碼 0；不收：印原因和法，結束碼 1
"""
import hashlib
import json
import re
import sys
import time
from pathlib import Path

from zhiyi import data_dir   # noqa: E402
from zhiyi.config import msg   # noqa: E402

PAGE = Path(__file__).resolve().parents[2] / "judge1.0" / "做一支py.md"   # agent 讀的那一頁；系統的程式在 tools/judge1，不跟它放一起（11/23：DeepSeek 把同一個資料夾裡的系統程式全讀了，還對著這支檢查改設計）
NAME_LINE = re.compile(r"(?:#+\s*)?(?:\d+[.、]\s*)?`?([^\W\d]\w*)`?(?:\(.*\))?")


def names_in(design):
    """設計.md 的字裡的函式名字，照出現的順序：名字自己一行（前面可以有 #、編號，後面可以有括號），下一個不是空的行以「- 拿到」開頭。"""
    lines = [line.strip() for line in design.splitlines() if line.strip() != ""]
    names = []
    for k in range(len(lines) - 1):
        found = NAME_LINE.fullmatch(lines[k])
        if found and lines[k + 1].startswith("- 拿到") and found.group(1) not in names:
            names.append(found.group(1))
    return names


# 那條法放在套件裡，不從 repo 的文件讀：pip install 之後 judge1.0/ 不在，讀檔會 FileNotFoundError。
# 文件 judge1.0/做一支py.md 也寫著同一句，tests/test_function_list.py 檢查兩邊一字不差。
LAW = "法：函式的數量定了，不能拆、不能加。一個函式卡住或超過簡單分數標準，是資料表示法不夠基本——回去重新定義它的拿到、交出、資料表示法，不拆函式。"


LAW_EN = ("The Law: the number of functions is fixed; do not split or add functions. When a function gets stuck or goes "
          "over the simplicity standard, its data representation is not basic enough: go back and redefine what it takes, "
          "what it returns and its data representation, instead of splitting it.")


def law():
    """那條法：函式的數量定了，不能拆、不能加。"""
    return msg(LAW_EN, LAW)


def records():
    """記下來的函式清單放在哪：外面的 紀錄/judge1函式清單/，不放在 agent 工作的那個 py 資料夾裡。
    11/23：DeepSeek 做設計時把自己資料夾裡的 函式清單.json 刪掉重記（rm -f … && python3 -m zhiyi.pipeline.function_list …）。清單放在它手邊，法就擋不住。"""
    return data_dir.where() / "紀錄" / "judge1函式清單"


def record_path(folder):
    """一支 py 的資料夾對到哪一個紀錄檔：資料夾的名字，加上完整路徑的指紋（不同地方同名的資料夾不會撞）。"""
    full = str(Path(folder).expanduser().resolve())
    return records() / "{}-{}.json".format(Path(full).name, hashlib.sha1(full.encode("utf-8"), usedforsecurity=False).hexdigest()[:8])


def record_of(folder):
    """這支 py 記下的那一筆（{"資料夾", "函式", "時間"}）；還沒記過回 None。
    以前記在 py 資料夾裡的 函式清單.json（11/23 搬出來以前的）：第一次遇到就搬到新的地方。"""
    path = record_path(folder)
    old = Path(folder) / "函式清單.json"
    if not path.exists() and old.exists():
        row = json.loads(old.read_text(encoding="utf-8"))
        row["資料夾"] = str(Path(folder).expanduser().resolve())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
        old.unlink()
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def recorded(folder):
    """這支 py 記下的函式清單（一串名字）；還沒記過回 None。"""
    row = record_of(folder)
    return None if row is None else row["函式"]


def check(folder, sending=None):
    """收不收。回 (收了沒, 要印的字)。"""
    folder = Path(folder)
    from zhiyi import paths as zhiyi_paths
    design = zhiyi_paths.find_design(folder)
    if not design.exists():
        return False, msg("Refused: {} has no design file (the step-2 design goes there first)", "不收：{} 沒有 設計.md（第 2 步的設計要先寫在這裡）").format(folder)
    now = names_in(design.read_text(encoding="utf-8"))
    if not now:
        return False, msg("Refused: no function found in the design file. Write it as in 例子_condition_label.md: the function "
                          "name on its own line, the next line \"- 拿到：…\"",
                          "不收：設計.md 裡找不到函式。照 例子_condition_label.md 的排法寫：函式名自己一行，下一行「- 拿到：…」")
    kept = recorded(folder)
    sep = msg(", ", "、")
    if kept is None:
        row = {"資料夾": str(folder.expanduser().resolve()), "函式": now, "時間": time.strftime("%Y-%m-%d %H:%M")}
        path = record_path(folder)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
        kept = now
        said = msg("Function list recorded ({}): {}", "記下函式清單（{} 個）：{}").format(len(now), sep.join(now))
    else:
        said = msg("Function list ({}): {}", "函式清單（{} 個）：{}").format(len(kept), sep.join(kept))
    if sorted(now) != sorted(kept):
        return False, msg("Refused: the functions in the design file differ from the recorded list.\nrecorded: {}\ndesign file now: {}\n{}",
                          "不收：設計.md 裡的函式跟記下的清單不一樣。\n記下的：{}\n設計.md 現在：{}\n{}").format(sep.join(kept), sep.join(now), law())
    if sending is not None and sending not in kept:
        return False, msg("Refused: {} is not in the function list ({}).\n{}", "不收：{} 不在函式清單裡（{}）。\n{}").format(sending, sep.join(kept), law())
    return True, said


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(msg("usage: python3 -m zhiyi.pipeline.function_list <py folder> [function to send]",
                     "用法：python3 -m zhiyi.pipeline.function_list <py 的資料夾> [要送的函式]"))
    ok, said = check(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else None)
    print(said)
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
