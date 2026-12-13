"""問句落點：本機模型在推理裡自己問的句子，各提到題目的哪個字（臨時，2026-11-21，Opus 寫）

做什麼：拿一份 prompt 和用它跑過的幾場，數兩樣。
  1. 每一場自問幾句：第一次寫檔之前幾句（題目沒寫清楚）、寫了以後幾句（系統回的話沒講清楚）。
  2. 題目裡的每個字，有幾句自問提到它。排在最前面的那幾個字，就是題目裡要重寫的地方。
  只印數字，不印、不存任何一句推理（Opus 不讀本機模型的推理；kai 自己在 kai 頁讀）。
原意：kai 11/21「You only need to see how many turning points in the reasoning and how long」
  「got 40 plus key line that means a lot of crashing in there happened of the local model」
  「the local ai is ur key for verification」。過不過、幾輪都不算數，自問的句數才是題目清不清楚的量法。
不做什麼：不判斷那一句在問什麼、不改 prompt、不說該怎麼改（看到哪個字被問最多，Opus 回格式檔重寫那一段）。
誰用：Opus，每一批跑完先跑這支，回報的第一行就是它的數字。
用法：python3 實驗/問句落點.py <prompt 檔> <跑次資料夾名字的開頭>
  例：python3 實驗/問句落點.py 實驗/def/followed/prompt_寫_fo5.txt fo5p-fl-
"""
import json
import re
import sys
from pathlib import Path

from zhiyi import data_dir
from zhiyi.config import msg   # noqa: E402

QUESTION = re.compile(r"[^.?!\n]{15,220}\?")   # 跟 N版本/記問題.py 同一個數法
WORD = re.compile(r"[A-Za-z_]{3,}|[一-鿿]+")
SKIP = {"the", "and", "for", "with", "its", "each", "that", "this", "from", "not", "has", "are", "these", "when", "your",
        "them", "other", "than", "does", "one", "can", "may", "true", "false", "else", "def", "task", "what", "use", "job",
        "write", "function", "item", "system", "gives", "names", "file", "code", "must_do", "example", "gets", "returns", "called_by"}
MOST = 15   # 印前幾個字


def prompt_words(text):
    """題目裡出現過的字（小寫、不重複），拿掉太普通的。"""
    words = []
    for w in WORD.findall(text):
        w = w.lower()
        if w in SKIP or w in words:
            continue
        words.append(w)
    return words


def has_log(folder):
    return (folder / "寫_response.json").exists() or (folder / "dsh_events.jsonl").exists()


def _questions_from_dsh_jsonl(path):
    before, after = [], []
    wrote = False
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip().startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        t = ev.get("type")
        if t == "thinking":
            found = QUESTION.findall(ev.get("text") or "")
            (after if wrote else before).extend(found)
        elif t == "tool_call" and ev.get("tool") in ("write", "edit", "write_file", "edit_file"):
            wrote = True
    return before, after


def questions_of(folder):
    """這一場的自問句子，分成兩堆：第一次 write／edit 之前、之後（支援 寫_response.json 與 dsh_events.jsonl）。"""
    folder = Path(folder)
    if folder.is_file():
        return _questions_from_dsh_jsonl(folder)
    if (folder / "寫_response.json").exists():
        before, after = [], []
        wrote = False
        for r in json.loads((folder / "寫_response.json").read_text(encoding="utf-8")):
            message = r["choices"][0]["message"]
            found = QUESTION.findall(message.get("reasoning_content") or "")
            if wrote:
                after.extend(found)
            else:
                before.extend(found)
            for call in message.get("tool_calls") or []:
                if call["function"]["name"] in ("write", "edit"):
                    wrote = True
        return before, after
    if (folder / "dsh_events.jsonl").exists():
        return _questions_from_dsh_jsonl(folder / "dsh_events.jsonl")
    return [], []


def count(words, sentences):
    """每個字有幾句提到它。"""
    out = {}
    for w in words:
        n = 0
        for s in sentences:
            if w in s.lower():
                n += 1
        out[w] = n
    return out


def main():
    if len(sys.argv) != 3:
        sys.exit(msg("usage: python3 -m zhiyi.metrics.question_trace <prompt file> <start of the run folder names>\n"
                     "  e.g.: python3 -m zhiyi.metrics.question_trace prompt_fo5.txt fo5p-fl-", __doc__.split("用法：")[1]))
    words = prompt_words(Path(sys.argv[1]).read_text(encoding="utf-8"))
    arg2 = Path(sys.argv[2])
    if arg2.is_file():
        folders = [arg2]
    else:
        stages = data_dir.where() / "stages"
        folders = [d for d in sorted(stages.iterdir()) if d.name.startswith(sys.argv[2]) and has_log(d)]
        if not folders:
            sys.exit(msg("{} has no run starting with {} that has a response file or dsh_events.jsonl",
                         "{} 裡沒有 {} 開頭、有回應檔或 dsh_events.jsonl 的跑次").format(stages, sys.argv[2]))
    all_before, all_after = [], []
    for d in folders:
        before, after = questions_of(d)
        all_before.extend(before)
        all_after.extend(after)
        print(msg("{}: {} self-questions ({} before writing, {} after)", "{}：自問 {} 句（寫之前 {}、寫了以後 {}）").format(
            d.name, len(before) + len(after), len(before), len(after)))
    print(msg("\n{} runs in all: {} self-questions ({} before writing, {} after)", "\n{} 場合計：自問 {} 句（寫之前 {}、寫了以後 {}）").format(
        len(folders), len(all_before) + len(all_after), len(all_before), len(all_after)))
    b, a = count(words, all_before), count(words, all_after)
    ranked = sorted(words, key=lambda w: -(b[w] + a[w]))
    print(msg("\nMost-asked words in the prompt (top {}):", "\n題目裡被問最多的字（前 {} 個）：").format(MOST))
    for w in ranked[:MOST]:
        if b[w] + a[w] == 0:
            break
        print(msg("  {:<14} before {:>3}   after {:>3}", "  {:<14} 寫之前 {:>3}   寫了以後 {:>3}").format(w, b[w], a[w]))


if __name__ == "__main__":
    main()
