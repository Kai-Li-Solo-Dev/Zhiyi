"""看設計：設計 py 的 agent 寫完 設計.md 的那一刻，系統把它讀到的事實印給它看，再問四個問題。一面鏡子，不是一道關。（kai 11/23 Y）

做什麼：給一支 py 的資料夾，印三段：
  一、我讀到這幾個函式（照 函式清單.py 的讀法）；一個都讀不到就說例子的排法在哪。
  二、原話.md 的範圍和每一條要求，原樣印出來；設計.md 有「要求對到哪個函式」那一段的話，印哪一條還沒有函式負責、哪個名字不在函式裡。
  三、四個問題（交接的 key、只活一輪的東西、條件和話、一開始的樣子）。
  原本還有一段「每個函式的例子讀不讀得動」，11/23 晚拿掉：那一段查的是格式，DeepSeek 對著它改了十幾輪，還寫探針檔去試怎樣會過，
  例子最後讀得動但沒有意義（一個函式 12 個參數）。把例子變成跑得動的假例子是第 3 步的工作，不在這裡查。
原意：11/23 DeepSeek 做設計三次——有檢查可以對時它對著格式改了四次、改到內容壞掉；檢查拿走以後它寫完就停，
  一份漏了「拿假例子跑」、一份系統讀不出函式名、例子很多跑不了，它都不知道。
  kai：檢查的原意是告訴你漏了什麼、把你帶回去重新定義，不是逼你改到過。
不做什麼：不說過或不過、不擋任何東西、不改任何檔、不記函式清單（清單照舊在第一次送本機 AI 時才記）。
  不判斷設計好不好、那個函式負責得對不對；只印讀到的事實和原話的字。
誰用：設計 py 的 agent，寫完 設計.md 以後打 harness design <這支 py 的資料夾>；改了再打一次。
用法：python3 -m zhiyi.pipeline.design_mirror <py 的資料夾>
"""
import re
import sys
from pathlib import Path

from zhiyi.pipeline import function_list   # noqa: E402
from zhiyi.config import msg   # noqa: E402

COVER = "要求對到哪個函式"   # the zh-TW title of the coverage section in the design file
COVER_EN = "Requirement Coverage"   # its English title; kp_design reads either (and a few close variants)
# Which spec headings hold the scope and what is left out. The keywords are the ones KP1 (kp_prep.parse_words_md)
# reads, so a spec that passes check-prep shows here too, whether its headings are Chinese or English.
SCOPE_SECTIONS = (("範圍", ("範圍", "邊界", "scope", "boundar")), ("留下", ("留下", "non-goal")))
QUESTIONS = [
    "一個函式交給另一個函式的東西：兩邊是不是用同一套 key？收的那一邊要不要先認是哪一種、再一格一格搬？",
    "一包一路傳下去的東西裡，有沒有只活一輪的？它們什麼時候清掉？",
    "「什麼情況下做什麼、說什麼」：條件寫在哪裡、要說的字寫在哪裡，是不是同一個地方？",
    "每個函式拿到的每一包東西：你寫得出它一開始的樣子嗎，每一格都在、都有值？",
]
QUESTIONS_EN = [
    ("What one function hands to another: do both sides use the same keys? Does the receiving side have to tell "
    "which kind it got first, then copy it field by field?"),
    "In a bundle passed all the way down, is anything alive for only one round? When is it cleared?",
    ("\"In which case do what, say what\": where are the conditions written, where are the words to say written, "
    "and is it the same place?"),
    ("Every bundle each function receives: can you write what it looks like at the start, with every field there "
    "and holding a value?"),
]


def questions():
    return msg(QUESTIONS_EN, QUESTIONS)


def count_line(design):
    """設計.md 自己寫「函式（N 個）」，系統讀到的個數不一樣：回一行事實；一樣、或設計沒寫個數，回 None。
    11/23：鏡子只推一次，DeepSeek 改完以後寫的是 8 個、系統只讀到 5 個（後面幾個的排法讀不出來），它不知道。"""
    said = re.search(r"函式（\s*(\d+)\s*個", design)
    if not said:
        return None
    names = function_list.names_in(design)
    if int(said.group(1)) == len(names):
        return None
    return msg("The design file says it has {} functions; the system reads {}: {}. For the ones it cannot read: "
               "the name goes on its own line and the next line starts with \"- 拿到\" (see the design format in docs/pipeline-spec.md).",
               "設計.md 寫「函式（{} 個）」，系統讀到 {} 個：{}。讀不到的那幾個：名字要自己一行，下一行以「- 拿到」開頭"
               "（見 docs/pipeline-spec.md 設計格式）。").format(*_count_args(said.group(1), names, msg("none at all", "一個都沒有")))


def same_line(design):
    """設計.md 自己寫的「函式（N 個）」跟系統讀到的個數一樣：回一行事實；不一樣、或設計沒寫個數，回 None。
    鏡子只在「之前說過不一樣、現在一樣了」那一刻用它（11/24：工人改對了以後鏡子不說話，它分不出是對了還是鏡子沒在看）。"""
    said = re.search(r"函式（\s*(\d+)\s*個", design)
    if not said:
        return None
    names = function_list.names_in(design)
    if int(said.group(1)) != len(names):
        return None
    return msg("The design file says it has {} functions; the system now reads {}: {}.",
               "設計.md 寫「函式（{} 個）」，系統現在讀到 {} 個：{}。").format(*_count_args(said.group(1), names, ""))


def _count_args(said, names, empty):
    """The format arguments of count_line / same_line."""
    return said, len(names), msg(", ", "、").join(names) or empty


def requirements(words):
    """原話.md / spec.md 裡「要求」(Requirements) 那一段編了號的每一條：[(號碼, 那一條的字), …]。
    用 KP1 的解析（kp_prep.parse_words_md）：中文、英文的標題，「1.」「1)」「REQ-1:」都讀得到，跟 check-prep 數的一樣。"""
    from zhiyi.pipeline import kp_prep
    return kp_prep.parse_words_md(words)["requirements"]


def section(words, title_has):
    """原話.md 裡標題有那幾個字（之一，英文不分大小寫）的那一段，原樣（不含標題）；沒有回空字串。
    title_has 可以是一個字串或一組字串。回 (標題們, 內文)。"""
    keys = (title_has,) if isinstance(title_has, str) else tuple(title_has)
    kept, titles = [], []
    inside = False
    for line in words.splitlines():
        if line.startswith("#"):
            inside = any(k in line.lower() for k in keys)
            if inside:
                titles.append(line.lstrip("#").strip())
            continue
        if inside:
            kept.append(line)
    return titles, "\n".join(kept).strip()


def covered(design):
    """設計.md「要求對到哪個函式」(Requirement Coverage) 那一段：{號碼: [函式名, …]}；沒有那一段回 None。
    一條一行，例「3：make_label、save_label」。用 KP2a 的解析（kp_design.parse_design_md），跟 check-design 讀的一樣。"""
    from zhiyi.pipeline import kp_design
    return kp_design.parse_design_md(design, strict=False)["covered"]


def look(folder_text):
    """回要印的整份字。"""
    folder = Path(folder_text).expanduser()
    from zhiyi import paths as zhiyi_paths
    design_path = zhiyi_paths.find_design(folder)
    if not design_path.exists():
        return msg("{} has no design file (設計.md / design.md) yet.", "{} 還沒有 設計.md。").format(folder)
    design = design_path.read_text(encoding="utf-8")
    names = function_list.names_in(design)
    out = [msg("Design mirror ({}): below are the facts the system read and a few questions. There is no pass or fail; "
               "change the design file as you judge, and run this again after a change.",
               "看設計（{}）：下面是系統讀到的事實和幾個問題。沒有過或不過；照你的判斷改 設計.md，改了可以再打一次。").format(design_path)]

    out.append("")
    out.append(msg("== 1. The functions I read ({}) ==", "== 一、我讀到的函式（{} 個）==").format(len(names)))
    if names:
        out.append(msg(", ", "、").join(names))
        if count_line(design):
            out.append(count_line(design))
    else:
        out.append(msg("None could be read. This is how the system finds a function: the name on its own line, and the next line "
                       "starting with \"- 拿到\" (see docs/pipeline-spec.md).",
                       "一個都讀不到。系統是這樣認函式的：名字自己一行，下一行以「- 拿到」開頭（見 docs/pipeline-spec.md）。"))

    out.append("")
    out.append(msg("== 2. The spec's scope and requirements (which function is responsible for each one?) ==",
                   "== 二、原話.md 的範圍和要求（每一條是哪個函式在負責？）=="))
    words_path = zhiyi_paths.find_spec(folder)
    if not words_path.exists():
        out.append(msg("This folder has no spec (spec.md / 原話.md).", "這個資料夾沒有 原話.md。"))
    else:
        words = words_path.read_text(encoding="utf-8")
        for title, keys in SCOPE_SECTIONS:
            titles, text = section(words, keys)
            if text:
                out.append(msg("(the spec's \"{}\" section, as written)".format(" / ".join(titles)),
                               "（原話.md「{}」那一段，原樣）".format(title)))
                out.append(text)
        rows = requirements(words)
        cover = covered(design)
        if rows:
            out.append(msg("(the spec's requirements, as written)", "（原話.md 的要求，原樣）"))
            for number, text in rows:
                out.append("{}. {}".format(number, text))
        if cover is None:
            out.append(msg("The design file has no \"## {}\" section yet. Add it at the end of the design file: for the scope, what is "
                           "kept, and each requirement above, one line naming the function responsible,".format(COVER_EN),
                           "設計.md 還沒有「{}」那一段。在設計.md 最後加這一段：上面的範圍、留下的東西、每一條要求，各一行寫是哪個函式在負責，".format(COVER)))
            out.append(msg("e.g. \"3: make_label, save_label\". If, while writing it, a requirement has no function responsible, "
                           "that is the piece the design is missing.",
                           "例：「3：make_label、save_label」。寫的時候發現有哪一條沒有函式在負責，就是設計漏了那一塊。"))
        else:
            quiet = True
            for number, text in rows:
                if number not in cover:
                    out.append(msg("  Requirement {} does not say who is responsible yet.", "  要求 {} 還沒有寫是誰在負責。").format(number))
                    quiet = False
                    continue
                real = [n for n in cover[number] if n in names]
                if cover[number] and not real:   # 那一條寫了英文的名字，卻沒有一個是系統讀到的函式（有一個讀得到就不說話：其他的可能只是值的名字）
                    out.append(msg("  None of the names under requirement {} is a function the system read: {}",
                                   "  要求 {} 寫的名字沒有一個是系統讀到的函式：{}").format(number, msg(", ", "、").join(dict.fromkeys(cover[number]))))
                    quiet = False
            if quiet:
                out.append(msg("  Every requirement names a function. (Whether that is the right one, the system does not judge.)",
                               "  每一條要求都寫了。（負責得對不對，系統不判斷。）"))

    out.append("")
    out.append(msg("== 3. Look back at four places (decide as you judge whether to change anything; which functions there are "
                   "and how to change them is up to you) ==",
                   "== 三、回頭看四個地方（照你的判斷決定要不要改；函式有哪幾個、怎麼改都由你）=="))
    for k, question in enumerate(questions(), 1):
        out.append("{}. {}".format(k, question))
    return "\n".join(out)


def main():
    if len(sys.argv) != 2:
        sys.exit(msg("usage: python3 -m zhiyi.pipeline.design_mirror <py folder>", "用法：python3 -m zhiyi.pipeline.design_mirror <py 的資料夾>"))
    print(look(sys.argv[1]))


if __name__ == "__main__":
    main()
