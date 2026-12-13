"""簡單分數（臨時，11/17 Opus 寫；kai「my simple is short, not too short, not too long」）

做什麼：量一個 def 的幾個數字，給 做一個def.py 和人看：
  路數（ruff 的 C901，人用的工具數「有幾條路」）、巢狀層數、行數（不算空行）、變數幾個。
  kai 讀起來舒服的那一級：key_lines／kind_of／sentences（路數 3～5、巢狀 ≤3、8～20 行）→ COMFORT。
不做什麼：不判斷好不好、不擋；顯示用的 def（大多是印給人看的字，像 now）kai 說可以大一點，由人看。
用法：python3 實驗/簡單分數.py <py 檔> [def 名]
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys


def _default_ruff() -> str:
    env_ruff = os.environ.get("ZHIYI_RUFF", "").strip()
    if env_ruff:
        return env_ruff
    try:
        from zhiyi import config as zhiyi_config  # noqa: E402
        return zhiyi_config.find_ruff()
    except Exception:
        return shutil.which("ruff") or "ruff"


RUFF = _default_ruff()


def _msg(en, zh):
    """User-facing text in the configured language (zhiyi.config.msg); this file also runs as a script."""
    from zhiyi.config import msg
    return msg(en, zh)


# The simplicity scores in English output. The rows themselves keep their keys (路數 / 巢狀 / 行數 / 變數):
# they are data, read by kp_design, kp_build, the reports and the stored compare records.
METRIC_EN = {"路數": "paths", "巢狀": "nesting", "行數": "lines", "變數": "variables"}


def row_text(row):
    """One measured row as printed: the dict itself (zh-TW), or the same dict with English keys (en)."""
    return _msg(str({METRIC_EN.get(k, k): v for k, v in row.items()}), str(row))


def score_line(row, limit, label_en, label_zh, struct):
    """The line the CLI prints for one def: row, standard, what is over (if anything), structure.
    zh-TW is exactly what `print(r, standard, over, "｜" + struct)` printed before."""
    over = [(k, row[k], v) for k, v in limit.items() if row[k] > v]
    standard = _msg(
        f"| standard{f' ({label_en})' if label_en else ''}: " + ", ".join(f"{METRIC_EN.get(k, k)} {v}" for k, v in limit.items()),
        f"｜標準{f'（{label_zh}）' if label_zh else ''}：" + "、".join(f"{k} {v}" for k, v in limit.items()))
    over_txt = _msg("| over: " + ", ".join(f"{METRIC_EN.get(k, k)} {n} > {v}" for k, n, v in over),
                    "｜超過：" + "、".join(f"{k} {n} > {v}" for k, n, v in over)) if over else ""
    return " ".join([row_text(row), standard, over_txt, _msg("| ", "｜") + struct])
COMFORT = {"路數": 6, "巢狀": 3, "行數": 25}   # 超過就列出來（kai 舒服的那一級再寬一點）
COMFORT_RUST = {"路數": 10, "巢狀": 3, "行數": 40}   # Rust 的那一組（kai 11/25：「standard for rust need different scale but still be manageable」）：
# 巢狀跟 Python 一樣；路數、行數放寬——Rust 把失敗的路寫出來（Python 的錯誤自己往外飛，量不到）、會爆的算術要檢查、
# 一張表是一格一條路、型別和排版多幾行。同一份設計 read_gguf 兩種語言量過：巢狀一樣，路數行數 Rust 大五成到兩倍多。


def depth(node, d=0):
    """最深巢狀幾層（for／while／if／with／try 各算一層；elif 跟它前面的 if 算同一層，11/18）。"""
    best = d
    for c in ast.iter_child_nodes(node):
        inc = 1 if isinstance(c, (ast.For, ast.While, ast.If, ast.With, ast.Try)) else 0
        if isinstance(node, ast.If) and node.orelse == [c] and isinstance(c, ast.If):
            inc = 0   # elif：Python 存成「else 裡只放一個 if」，人讀是同一層
        best = max(best, depth(c, d + inc))
    return best


def paths(code):
    """ruff C901：{def 名: 路數}（只有最上層的 def）。"""
    ruff_bin = RUFF if os.path.isfile(RUFF) else _default_ruff()
    out = subprocess.run([ruff_bin, "check", "--no-cache", "--isolated", "--output-format", "json", "--select", "C901",
                          "--config", "lint.mccabe.max-complexity = 0", "--stdin-filename", "x.py", "-"],
                         input=code, capture_output=True, text=True)
    got = {}
    for h in json.loads(out.stdout or "[]"):
        m = re.match(r"`(\w+)` is too complex \((\d+)", h["message"])
        if m:
            got[m.group(1)] = int(m.group(2))
    return got


def ast_cyclomatic_complexity(func_node):
    """True McCabe / radon-equivalent cyclomatic complexity for a Python function AST node.

    Unlike ruff C901, this counts boolean operators (`and` / `or`), comprehension loops & filters,
    ternary expressions, and `with` / `assert` / `match` branches so complex one-liners cannot
    silently bypass the simplicity gate.
    """
    cc = 1
    for node in ast.walk(func_node):
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp, ast.Assert)):
            cc += 1
        elif isinstance(node, ast.comprehension):
            cc += 1 + len(node.ifs)
        elif isinstance(node, ast.BoolOp):
            cc += max(0, len(node.values) - 1)
        elif hasattr(ast, "match_case") and isinstance(node, ast.match_case):
            pat = getattr(node, "pattern", None)
            is_wildcard = isinstance(pat, getattr(ast, "MatchAs", ())) and pat.pattern is None and pat.name is None
            if not is_wildcard:
                cc += 1
    return cc


def measure(code, name=None):
    """回 [{def, 路數, 巢狀, 行數, 變數}]；name 有給就只回那一個。"""
    from zhiyi.metrics import strip_comments
    tree = ast.parse(code)
    p = paths(code)
    rows = []
    for d in tree.body:
        if isinstance(d, ast.FunctionDef) and (name is None or d.name == name):
            seg = strip_comments.strip_comments(ast.get_source_segment(code, d))   # 行數不算註解（11/18 kai：註解拿掉也讀得懂結構；jm5-a 32 行裡 10 行是註解）
            true_cc = max(p.get(d.name, 1), ast_cyclomatic_complexity(d))
            rows.append({"def": d.name, "路數": true_cc, "巢狀": depth(d),
                         "行數": sum(1 for line in seg.splitlines() if line.strip()),
                         "變數": len({n.id for n in ast.walk(d) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)})})
    return rows


def structure(code, name):
    """一個 def 用了什麼結構，一行事實（11/24 kai：報告要說得出「短了但是複雜」——判斷和迴圈被擠進一行，行數、路數、巢狀都量不到）。
    寫出來的：自己佔一行的 if／for／while。擠在一行裡的：`a if c else b`、`[x for …]`、`(x for …)`。不給線、不說好不好。"""
    for d in ast.parse(code).body:
        if isinstance(d, ast.FunctionDef) and d.name == name:
            nodes = list(ast.walk(d))
            written_if = sum(isinstance(n, ast.If) for n in nodes)
            written_loop = sum(isinstance(n, (ast.For, ast.While)) for n in nodes)
            inline_if = sum(isinstance(n, ast.IfExp) for n in nodes)
            inline_loop = sum(isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)) for n in nodes)
            longest = max(len(line) for line in ast.get_source_segment(code, d).splitlines())
            return _msg("structure: written ifs {}, loops {}; inline ifs {}, loops {}; longest line {} chars",
                        "結構：寫出來的判斷 {}、迴圈 {}；擠在一行裡的判斷 {}、迴圈 {}；最長的一行 {} 字").format(written_if, written_loop, inline_if, inline_loop, longest)
    return ""


def rust_blank(code):
    """Rust 的程式拿掉註解、把字串與字元常值裡的字換成空白（括號和關鍵字才不會數到字串裡的）。行數不變。"""
    code = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), code, flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    # 先清字元／位元組常值（如 '"'、b'"'、'\''），避免內含雙引號誤觸發後面的字串比對吞掉整段程式
    code = re.sub(r"b?'(\\.|[^'\\\n])'", lambda m: " " * len(m.group(0)), code)
    code = re.sub(r'"(\\.|[^"\\])*"', lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', code)
    return code


def rust_functions(code):
    """回 [(名字, 參數那一段的字, 從 fn 到最後一個 } 的字)]：最外面的每一個 fn。"""
    clean = rust_blank(code)
    found = []
    at = 0
    while True:
        m = re.compile(r"\bfn\s+(\w+)").search(clean, at)
        if m is None:
            return found
        open_at = clean.find("{", m.end())
        if open_at == -1:
            return found
        deep = 0
        end = open_at
        for i in range(open_at, len(clean)):
            if clean[i] == "{":
                deep += 1
            if clean[i] == "}":
                deep -= 1
                if deep == 0:
                    end = i
                    break
        head = clean[m.end():open_at]
        found.append((m.group(1), head, clean[m.start():end + 1]))
        at = end + 1


CONTROL = re.compile(r"(?:^|=>|=|\breturn\b)\s*(\}\s*)?(else\s+)?(if|else|for|while|loop|match)\b")
# 12/2：不只一行開頭——`=> match`、`let x = match`、`return if` 開的大括號也是判斷（rustfmt 會把 `=> { match … }` 排成 `=> match …`，原本會少算一層）。


def rust_depth(body):
    """判斷和迴圈最深疊幾層：只算 if／else／for／while／loop／match 開的大括號，其他的（struct、closure、match 的一格）不算。"""
    stack = []
    deepest = 0
    last = 0
    for i, ch in enumerate(body):
        if ch == "{":
            piece = body[last:i]
            is_control = CONTROL.search(piece) is not None
            stack.append(is_control)
            deepest = max(deepest, sum(1 for x in stack if x))
            last = i + 1
        if ch == "}":
            if stack:
                stack.pop()
            last = i
        if ch == ";":
            last = i + 1
    return deepest


RUST_STYLE = "max_width=120,use_small_heuristics=Max"


def rust_same_shape(code):
    """量以前先把 Rust 的程式排成同一個樣子（rustfmt，一行最寬 120 字；use_small_heuristics=Max：呼叫、struct 的寫法放得下一行就一行）。
    kai 12/2「do both」：rustfmt 預設把函式開頭、Call::HtoD { to, from, bytes } 這種一個欄位拆一行，行數被排版撐大（wire 的 put_weight 42、step_calls 47）；
    跟 C 的 c_same_shape 同一個意思——系統自己排了再量，量到的數字就不看排版。rustfmt 沒有、或排不了，就照原來的字量。"""
    import subprocess
    try:
        done = subprocess.run(["rustfmt", "--edition", "2021", "--config", RUST_STYLE], input=code, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return code
    if done.returncode != 0 or done.stdout.strip() == "":
        return code
    return done.stdout


def measure_rust(code, name=None):
    """Rust 的那幾格，回的樣子跟 measure 一樣。路數 = 1 ＋ if、while、for、&&、|| 的個數 ＋ 每個 match 的格數減 1。
    先用 rust_same_shape 排成同一個樣子再量。"""
    code = rust_same_shape(code)
    rows = []
    for fn_name, head, text in rust_functions(code):
        if name is not None and fn_name != name:
            continue
        body = text[text.find("{"):]
        count = 1
        for word in (r"\bif\b", r"\bwhile\b", r"\bfor\b", r"&&", r"\|\|"):
            count += len(re.findall(word, body))
        count += len(re.findall(r"=>", body)) - len(re.findall(r"\bmatch\b", body))
        params = [x for x in head[head.find("(") + 1:head.rfind(")")].split(",") if x.strip()]
        rows.append({"def": fn_name, "路數": count, "巢狀": rust_depth(body),
                     "行數": sum(1 for line in text.splitlines() if line.strip()),
                     "變數": len(re.findall(r"\blet\b", body)) + len(params)})
    return rows


def structure_rust(code, name):
    """一個 fn 用了什麼結構，一行事實；不給線、不說好不好（11/25 kai：Rust 先只印數字）。"""
    for fn_name, head, text in rust_functions(code):
        if fn_name != name:
            continue
        body = text[text.find("{"):]
        chains = [len(re.findall(r"\.\s*\w+\s*(::<[^>]*>)?\(", piece)) for piece in re.split(r"[;{}]", body)]
        return _msg("structure: branches {} (if {}, match {}), loops {}; ? {}; unsafe {}; "
                    "longest call chain in one statement {}; longest line {} chars",
                    "結構：判斷 {}（if {}、match {}）、迴圈 {}；? {} 個；unsafe {} 個；一句裡串起來的呼叫最多 {} 個；最長的一行 {} 字").format(
            len(re.findall(r"\bif\b", body)) + len(re.findall(r"\bmatch\b", body)),
            len(re.findall(r"\bif\b", body)), len(re.findall(r"\bmatch\b", body)),
            len(re.findall(r"\b(for|while|loop)\b", body)), body.count("?"), len(re.findall(r"\bunsafe\b", body)),
            max(chains) if chains else 0, max(len(line) for line in text.splitlines()))
    return ""


C_HEAD = re.compile(r"^[ \t]*(?:static\s+|inline\s+|extern\s+)*[A-Za-z_][\w \t\*]*?\b(\w+)\s*\(([^;{}()]*)\)\s*\{", re.M)
C_CONTROL = re.compile(r"^\s*(\}\s*)?(else\s+)?(if|else|for|while|do|switch)\b")


def c_functions(code):
    """C 的程式（11/29）：回 [(名字, 參數那一段的字, 從開頭那一行到最後一個 } 的字)]，最外面的每一個函式定義。註解、字串先拿掉（跟 Rust 同一個 rust_blank）。"""
    clean = rust_blank(code)
    found = []
    at = 0
    while True:
        m = C_HEAD.search(clean, at)
        if m is None:
            return found
        if m.group(1) in ("if", "for", "while", "switch", "return", "sizeof"):
            at = m.end()
            continue
        open_at = m.end() - 1
        deep = 0
        end = open_at
        for i in range(open_at, len(clean)):
            if clean[i] == "{":
                deep += 1
            if clean[i] == "}":
                deep -= 1
                if deep == 0:
                    end = i
                    break
        found.append((m.group(1), m.group(2), clean[m.start():end + 1].strip("\n")))
        at = end + 1


def c_depth(body):
    """C 的判斷和迴圈最深疊幾層：跟 rust_depth 一樣只算判斷和迴圈開的大括號（if／else／for／while／do／switch）。"""
    stack = []
    deepest = 0
    last = 0
    paren = 0   # for (…; …; …) 括號裡的分號不是一句的結尾（11/29：dot_i8 的 for 被量成巢狀 0）
    for i, ch in enumerate(body):
        if ch == "(":
            paren += 1
        if ch == ")":
            paren = max(0, paren - 1)
        if ch == "{":
            stack.append(C_CONTROL.match(body[last:i]) is not None)
            deepest = max(deepest, sum(1 for x in stack if x))
            last = i + 1
        if ch == "}":
            if stack:
                stack.pop()
            last = i
        if ch == ";" and paren == 0:
            last = i + 1
    return deepest


C_STYLE = ("{BasedOnStyle: LLVM, IndentWidth: 4, ColumnLimit: 110, InsertBraces: true, AllowShortIfStatementsOnASingleLine: Never, "
           "AllowShortLoopsOnASingleLine: false, AllowShortBlocksOnASingleLine: Never, AllowShortFunctionsOnASingleLine: None}")


def c_same_shape(code):
    """量以前先把 C 的程式排成同一個樣子（clang-format：每個 if／for／while 補上大括號、一句一行）。
    kai 12/1：每個人、每個模型寫東西的習慣不一樣，不規定寫的人照哪一種排；系統自己排了再量，量到的數字就不看排版。
    機器上沒有 clang-format、或它排不了，就照原來的字量（回原來的字）。"""
    import subprocess
    try:
        done = subprocess.run(["clang-format", "--style=" + C_STYLE, "--assume-filename=x.c"], input=code, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return code
    if done.returncode != 0 or done.stdout.strip() == "":
        return code
    return done.stdout


def measure_c(code, name=None):
    """C 的那幾格，回的樣子跟 measure_rust 一樣（照 kai 給 Rust 的那一組標準）。路數 = 1 ＋ if、while、for、&&、||、?: 的個數 ＋ 每個 switch 的 case 數減 1。
    巢狀看大括號、行數看不空的行——都是先用 c_same_shape 排成同一個樣子以後量的，所以寫的人有沒有寫大括號、一行擠幾句都量到一樣的數字。"""
    code = c_same_shape(code)
    rows = []
    for fn_name, params, text in c_functions(code):
        if name is not None and fn_name != name:
            continue
        body = text[text.find("{"):]
        count = 1
        for word in (r"\bif\b", r"\bwhile\b", r"\bfor\b", r"&&", r"\|\|", r"\?"):
            count += len(re.findall(word, body))
        count += len(re.findall(r"\bcase\b|\bdefault\s*:", body)) - len(re.findall(r"\bswitch\b", body))
        declared = re.findall(r"(?:^|[;{(]\s*)(?:const\s+)?(?:unsigned\s+|signed\s+)?(?:int|float|double|char|long|short|size_t|u?int\d+_t|__m\w+|\w+_t)\b[\s\*]+\w+", body)
        rows.append({"def": fn_name, "路數": count, "巢狀": c_depth(body),
                     "行數": sum(1 for line in text.splitlines() if line.strip()),
                     "變數": len(declared) + len([x for x in params.split(",") if x.strip() and x.strip() != "void"])})
    return rows


def structure_c(code, name):
    """C 的一個函式用了什麼結構，一行事實；不給線、不說好不好（照 structure_rust）。"""
    for fn_name, _, text in c_functions(c_same_shape(code)):
        if fn_name != name:
            continue
        body = text[text.find("{"):]
        return _msg("structure: branches {} (if {}, switch {}), loops {}; wide intrinsics (_mm...) {}; goto {}; longest line {} chars",
                    "結構：判斷 {}（if {}、switch {}）、迴圈 {}；寬指令（_mm 開頭的）{} 個；goto {} 個；最長的一行 {} 字").format(
            len(re.findall(r"\bif\b", body)) + len(re.findall(r"\bswitch\b", body)),
            len(re.findall(r"\bif\b", body)), len(re.findall(r"\bswitch\b", body)),
            len(re.findall(r"\b(for|while|do)\b", body)), len(re.findall(r"\b_mm\w*\(", body)), len(re.findall(r"\bgoto\b", body)),
            max(len(line) for line in text.splitlines()))
    return ""


def _brace_functions(code, pat):
    clean = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", "", code)
    found = []
    at = 0
    while True:
        m = re.search(pat, clean[at:], re.M)
        if m is None:
            return found
        start = at + m.start()
        brace = at + m.end() - 1
        deep = 0
        end = len(clean) - 1
        for i in range(brace, len(clean)):
            if clean[i] == "{":
                deep += 1
            elif clean[i] == "}":
                deep -= 1
                if deep == 0:
                    end = i
                    break
        found.append((m.group(1), m.group(2), clean[start:end + 1].strip("\n")))
        at = end + 1


def ts_functions(code):
    return _brace_functions(code, r"^[ \t]*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)\s*(?:<[^>{}]*>)?\s*\(([^)]*)\)[^{;]*\{")


def measure_ts(code, name=None):
    rows = []
    for fn_name, params, text in ts_functions(code):
        if name is not None and fn_name != name:
            continue
        body = text[text.find("{"):]
        count = 1
        for word in (r"\bif\b", r"\bwhile\b", r"\bfor\b", r"&&", r"\|\|", r"\?(?!\.)", r"\bcatch\b"):
            count += len(re.findall(word, body))
        count += max(0, len(re.findall(r"\bcase\b", body)) - len(re.findall(r"\bswitch\b", body)))
        declared = re.findall(r"\b(?:const|let|var)\s+[A-Za-z_]\w*", body)
        rows.append({"def": fn_name, "路數": count, "巢狀": c_depth(body),
                     "行數": sum(1 for line in text.splitlines() if line.strip()),
                     "變數": len(declared) + len([x for x in params.split(",") if x.strip()])})
    return rows


def structure_ts(code, name):
    for fn_name, _, text in ts_functions(code):
        if fn_name != name:
            continue
        body = text[text.find("{"):]
        return _msg("structure: branches {}, loops {}; longest line {} chars",
                    "結構：判斷 {}、迴圈 {}；最長的一行 {} 字").format(
            len(re.findall(r"\bif\b|\bswitch\b", body)),
            len(re.findall(r"\b(?:for|while)\b", body)),
            max((len(line) for line in text.splitlines()), default=0),
        )
    return ""


def go_functions(code):
    return _brace_functions(code, r"^[ \t]*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\(([^)]*)\)[^{;]*\{")


def measure_go(code, name=None):
    rows = []
    for fn_name, params, text in go_functions(code):
        if name is not None and fn_name != name:
            continue
        body = text[text.find("{"):]
        count = 1
        for word in (r"\bif\b", r"\bfor\b", r"&&", r"\|\|"):
            count += len(re.findall(word, body))
        count += max(0, len(re.findall(r"\bcase\b", body)) - len(re.findall(r"\bswitch\b|\bselect\b", body)))
        declared = re.findall(r"\b[A-Za-z_]\w*\s*:=", body)
        rows.append({"def": fn_name, "路數": count, "巢狀": c_depth(body),
                     "行數": sum(1 for line in text.splitlines() if line.strip()),
                     "變數": len(declared) + len([x for x in params.split(",") if x.strip()])})
    return rows


def structure_go(code, name):
    for fn_name, _, text in go_functions(code):
        if fn_name != name:
            continue
        body = text[text.find("{"):]
        return _msg("structure: branches {}, loops {}; longest line {} chars",
                    "結構：判斷 {}、迴圈 {}；最長的一行 {} 字").format(
            len(re.findall(r"\bif\b|\bswitch\b", body)),
            len(re.findall(r"\bfor\b", body)),
            max((len(line) for line in text.splitlines()), default=0),
        )
    return ""


def over(row):
    """超過舒服範圍的那幾格：['路數 18 > 6', …]。"""
    return [f"{k} {row[k]} > {v}" for k, v in COMFORT.items() if row[k] > v]


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        text = f.read()
    # C (judge1.0 runs, 寫_設定.json 語言：c, 11/29), TypeScript and Go use kai's Rust set of limits
    for flag, measure_fn, struct_fn, label_en, label_zh in (
            ("--c", measure_c, structure_c, "C, same set as Rust", "C，跟 Rust 同一組"),
            ("--ts", measure_ts, structure_ts, "TypeScript", "TypeScript"),
            ("--go", measure_go, structure_go, "Go", "Go"),
            ("--rust", measure_rust, structure_rust, "Rust", "Rust")):
        if flag in sys.argv:
            only = [a for a in sys.argv[2:] if a != flag]
            for r in measure_fn(text, only[0] if only else None):
                print(score_line(r, COMFORT_RUST, label_en, label_zh, struct_fn(text, r["def"])))
            sys.exit()
    for r in measure(text, sys.argv[2] if len(sys.argv) > 2 else None):
        print(score_line(r, COMFORT, "", "", structure(text, r["def"])))
