"""拿掉註解（臨時，11/18 Opus 寫；kai Y：「we only want to take away citation and we don't want to mess with the structure」）

做什麼：用 Python 內建的 tokenize 找出每一個 # 註解，只把那一段切掉；整行只有註解的整行拿掉；其他字（引號、縮排、換行、長 dict 的排法）一個都不動。
  字串裡的 # 不是註解，tokenize 本來就分得出來。docstring 不是註解，預設不拿。
  docstrings=True（11/18 kai Y：跟另一支去註解.py 併成這一支，「想疊就是有哪裡錯了」）：自己一行的字串（docstring）也整行拿掉——
  只給 kai 和 Opus 看（kai「for me and u to see better only」：Devstral 每個 def 都寫 8～10 行 docstring，結構看不清楚）。
不做什麼：不在 Bolt 寫的時候拿（註解是它對步驟的鷹架）；預設只在交出的程式放進 py（系統代交、Opus 放）那一刻用。不用 ast.unparse（會把引號改成單引號、長的 dict 擠回一行）。
  docstrings=True 的結果不放進 py、不給模型、不拿去考試或量分數。
誰用：Opus 放進 py 時；簡單分數.py 算行數；stage_run 跑完存 <工作>_code_乾淨.py、印給 Opus 的那段（docstrings=True）。
  `python3 實驗/工具箱/拿掉註解.py <檔> [--docstrings]` 印拿掉後的樣子。
"""
import io
import sys
import tokenize


def strip_comments(text, docstrings=False):
    """回拿掉 # 註解的程式字；docstrings=True 時，自己一行的字串（docstring）的那幾行也整行拿掉。"""
    cut = {}   # 第幾行（1 起算）→ 註解從第幾個字開始
    drop = set()   # docstrings=True：整行拿掉的行（1 起算）
    toks = list(tokenize.generate_tokens(io.StringIO(text).readline))
    for i, tok in enumerate(toks):
        if tok.type == tokenize.COMMENT:
            cut[tok.start[0]] = tok.start[1]
        elif docstrings and tok.type == tokenize.STRING:
            prev = None   # 前一個不是空行、不是註解的字
            for p in reversed(toks[:i]):
                if p.type not in (tokenize.NL, tokenize.COMMENT):
                    prev = p
                    break
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            alone = prev is None or prev.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING)
            if alone and nxt is not None and nxt.type == tokenize.NEWLINE:   # 自己一行的字串＝docstring
                drop.update(range(tok.start[0], tok.end[0] + 1))
    out = []
    for i, line in enumerate(text.splitlines(keepends=True), 1):
        if i in drop:
            continue
        if i not in cut:
            out.append(line)
            continue
        kept = line[:cut[i]].rstrip()
        if kept:
            out.append(kept + "\n")
    return "".join(out)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        print(strip_comments(f.read(), docstrings="--docstrings" in sys.argv), end="")
