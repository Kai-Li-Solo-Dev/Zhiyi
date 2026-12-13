"""harness 的出口：一個 MCP server，Claude 從這裡拿 harness 的事實（2026-11-22，Opus 寫，kai Y）

做什麼：照 MCP 的 stdio 講法（一行一個 JSON-RPC 訊息）回答三種問話：initialize、tools/list、tools/call。
  現在只有一個工具 report：給場名，交回 事實報告.py 的報告。
原意：kai 11/22「wrap the harness together and allow only one point in and out, like a MCP service」。
  以後 harness 要給 Claude 的東西，都加在 TOOLS 這張表，不另開別的路。
不做什麼：不自己算任何事實（事實在 事實報告.py）；不改任何檔；不裝套件（只用 Python 內建的，搬到筆電也能跑）。
  工具出錯不讓 server 停：錯誤當成工具的回話交回去，裡面寫哪裡不對、該怎麼叫。
誰用：Claude Code（用 --mcp-config 或 claude mcp add 接上）；Claude 看到的工具名是 mcp__harness__report。
  同一張 TOOLS 表也給 shell 的門用（bin/harness），內容只有這一份。
試法：printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python3 server.py
"""
import json
import os
import sys
from pathlib import Path

from zhiyi.cli import fact_report
from zhiyi import pipeline as _pipeline
from zhiyi.config import msg


def run_report(arguments):
    run = arguments.get("run")
    if not isinstance(run, str) or run == "":
        raise ValueError(msg("run needs a run name (a folder under stages), e.g. fo5q-fl-a-1",
                             "run 要給場名（stages 底下的資料夾名），例：fo5q-fl-a-1"))
    return fact_report.report(run)


def run_py_report(arguments):
    folder = arguments.get("folder")
    if not isinstance(folder, str) or folder == "":
        raise ValueError(msg("folder needs a py folder (with spec.md / 原話.md and 場.jsonl)",
                             "folder 要給一支 py 的資料夾（裡面有 原話.md 和 場.jsonl）"))
    full = fact_report.py_report(folder)
    # 12/02 kai：agent 做 harness 的工作時，長的東西屬於 harness，放在我們的資料夾，不放 Claude Code 自己的暫存區。
    # 整份報告（四萬多字）印在畫面上會被 Claude Code 存進它的設定資料夾，工人去讀就停在權限詢問。
    # 所以整份寫進這支 py 的資料夾的 報告.txt，畫面上只印分數那幾行和路徑。
    path = Path(folder).resolve() / "報告.txt"
    path.write_text(full, encoding="utf-8")
    record = Path(folder).resolve() / SENT_DESIGN
    sent = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
    keep = []
    for line in full.split("\n"):
        if line.startswith(("-- ", "第幾：", "{'def'", "函式清單", "Unit size:", "⚠ Unit size:", "⚠ 函式清單", "[compare 對照]", "[compare vs actual]", "⚠ compare", "- ")):
            keep.append(line.split("｜結構")[0].split(" | structure:")[0])
        if line.startswith("-- ") and ("：" in line or ":" in line):
            name = line[3:].split("：")[0].split(":")[0]
            if name in sent and sent[name] != design_section(folder, name):
                keep.append(msg("⚠ Design changed: {}'s section in the design file changed after it was last sent; the current code "
                                "follows the old design. Redo its prompt from the current design and send again",
                                "⚠ 設計改過：{} 最後一次送出以後，設計.md 裡它的那一段改了，現在的程式是照舊的設計寫的——要照現在的設計重做 prompt、重送").format(name))
    return msg("The full report is in {} ({} chars: the owner's words and requirements, each function's results and code, the whole file). "
               "Below are only each function's results:\n{}",
               "整份報告寫在 {}（{} 字；原話和要求、每個函式的成績和程式、整支）。下面只是每個函式的成績：\n{}").format(
        path, len(full), "\n".join(keep))


SEND = Path(_pipeline.__file__).resolve().parent / "send.sh"   # 原 tools/judge1/送.sh（#15）



# 12/02 kai：寫 prompt 的工人要自己判斷「設計是不是改過」，判斷錯了兩次（網頁 handle 一次、home_page／matter_page／handle 三個一次），
# 程式是照舊的設計寫的、測試才抓到。這件事系統做得到，不讓 agent 去猜：送出的時候記下那個函式在 設計.md 的那一段，
# harness py 拿現在的那一段比，不一樣就在成績旁邊標出來。
SENT_DESIGN = "設計_送出時.json"


def design_section(folder, name):
    """設計.md / design.md 裡一個函式的那一段（委託給 judge1/關鍵點.py 唯一解析器）。沒有就是 ""。"""
    from zhiyi import paths as zhiyi_paths
    path = zhiyi_paths.find_design(Path(folder))
    if not path.exists():
        return ""
    from zhiyi.pipeline import keypoints
    parsed = keypoints.parse_design_md(path.read_text(encoding="utf-8"), strict=False)
    for fn in parsed["functions"]:
        if fn["name"] == name:
            return fn["raw_section"]
    return ""

def _score_file(path_str):
    """用 簡單分數.py 量一個 .py/.rs/.c 檔裡每個函式的簡單分數，回 (摘要文字, 統計 dict)。"""
    p = Path(path_str)
    if not p.is_file():
        raise ValueError(msg("No such file: {}", "沒有這個檔：{}").format(path_str))
    code = p.read_text(encoding="utf-8")
    from zhiyi.metrics import complexity

    ext = p.suffix.lower()
    if ext == ".rs":
        rows = complexity.measure_rust(code)
        struct_fn, limit, label = complexity.structure_rust, complexity.COMFORT_RUST, "Rust"
    elif ext in (".c", ".h"):
        rows = complexity.measure_c(code)
        struct_fn, limit, label = complexity.structure_c, complexity.COMFORT_RUST, "C"
    else:
        rows = complexity.measure(code)
        struct_fn, limit, label = complexity.structure, complexity.COMFORT, "Python"

    if not rows:
        return msg("{} ({}): no function found", "{}（{}）：沒有讀到任何函式").format(p.name, label), {"count": 0, "over": 0, "max_p": 0, "max_d": 0, "max_l": 0}
    name_of = complexity.METRIC_EN.get
    standard = msg("| standard ({}): ".format(label) + ", ".join("{} {}".format(name_of(k, k), v) for k, v in limit.items()),
                   "｜標準（{}）：".format(label) + "、".join("{} {}".format(k, v) for k, v in limit.items()))
    lines = [msg("== {} ({}, {} functions) ==", "== {}（{}，{} 個函式）==").format(p.name, label, len(rows))]
    over_count = 0
    for r in rows:
        beyond = [msg("{} {} > {}".format(name_of(k, k), r[k], v), "{} {} > {}".format(k, r[k], v)) for k, v in limit.items() if r[k] > v]
        if beyond:
            over_count += 1
        over_txt = msg("| over: " + ", ".join(beyond), "｜超過：" + "、".join(beyond)) if beyond else msg("| within limits", "｜在線內")
        lines.append("{} {} {} {}{}".format(complexity.row_text(r), standard, over_txt, msg("| ", "｜"), struct_fn(code, r["def"])))
    stats = {
        "count": len(rows),
        "over": over_count,
        "max_p": max(r["路數"] for r in rows),
        "max_d": max(r["巢狀"] for r in rows),
        "max_l": max(r["行數"] for r in rows),
    }
    return "\n".join(lines), stats


def run_compare(arguments):
    """judge1.0 第 2 步：拿兩種寫法（兩個程式草稿檔）直接用 簡單分數.py 量，並排比較哪種結構更簡單、有沒有超線。"""
    a, b = arguments.get("a"), arguments.get("b")
    if not isinstance(a, str) or not isinstance(b, str) or a == "" or b == "":
        raise ValueError(msg("compare needs two code files: zhiyi compare <draft A> <draft B>",
                             "compare 要兩個程式檔：harness compare <做法A> <做法B>"))
    ta, sa = _score_file(a)
    tb, sb = _score_file(b)
    summary = msg(
        "== Comparison ==\n"
        "A ({}): {} functions, max paths {}, max nesting {}, longest {} lines, {} over the standard\n"
        "B ({}): {} functions, max paths {}, max nesting {}, longest {} lines, {} over the standard",
        "== 比較摘要 ==\n"
        "A（{}）：{} 個函式、最大路數 {}、最大巢狀 {}、最長 {} 行、超過標準 {} 個\n"
        "B（{}）：{} 個函式、最大路數 {}、最大巢狀 {}、最長 {} 行、超過標準 {} 個"
    ).format(
        Path(a).name, sa["count"], sa["max_p"], sa["max_d"], sa["max_l"], sa["over"],
        Path(b).name, sb["count"], sb["max_p"], sb["max_d"], sb["max_l"], sb["over"],
    )
    return "\n\n".join([ta, tb, summary])


def run_send(arguments):
    """judge1.0 那一頁的第 4 步：把一個函式的 prompt 送給本機 AI、拿假例子跑。叫 tools/judge1/送.sh，原樣交回它印的字；
    這一場沒有全過（或被擋）就丟 ValueError，門就用不是 0 的結束碼結束。agent 從這個門送，不用知道系統的程式放在哪。"""
    import subprocess
    prompt, cases = arguments.get("prompt"), arguments.get("cases")
    if not isinstance(prompt, str) or not isinstance(cases, str) or prompt == "" or cases == "":
        raise ValueError(msg("send needs two files: prompt, cases", "send 要兩樣：prompt 檔、假例子檔"))
    folder = Path(cases).resolve().parent
    _kp_mod().check_single_send(prompt, cases)
    try:
        name = json.loads(Path(cases).read_text(encoding="utf-8"))["函式"]
    except Exception:
        name = ""
    section = design_section(folder, name)
    runs = folder / "場.jsonl"
    before = runs.read_text(encoding="utf-8").count("\n") if runs.exists() else 0
    done = subprocess.run([str(SEND), prompt, cases], capture_output=True, text=True, env={**os.environ, "ZHIYI_PYTHON": sys.executable})
    after = runs.read_text(encoding="utf-8").count("\n") if runs.exists() else 0
    if name and after > before:   # 真的送出、記了一場：記下送出時設計那一段
        record = folder / SENT_DESIGN
        sent = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
        sent[name] = section
        record.write_text(json.dumps(sent, ensure_ascii=False, indent=1), encoding="utf-8")
    text = (done.stdout + done.stderr).rstrip("\n")
    if done.returncode != 0:
        raise ValueError(text)
    return text


def run_try(arguments):
    """judge1.0 第 3～4 步：設計 prompt 的 agent 送本機 AI 以前，拿自己手上的一段程式跑假例子，看假例子分不分得出對和錯。
    跟 send 考的時候同一條路：已有的函式.ready_functions 拿放在前面的函式、讀假例子旁邊的 假的.py、叫 考.check（它自己讀 import.txt）。
    不送本機 AI、不記 場.jsonl、不存成一場。（kai 11/24：這是我們沒給的工具——之前每個 agent 都自己去讀 考.py 來叫）"""
    code, prompt, cases = arguments.get("code"), arguments.get("prompt"), arguments.get("cases")
    for value in (code, prompt, cases):
        if not isinstance(value, str) or value == "":
            raise ValueError(msg("try needs three files: code, prompt, cases", "try 要三樣：程式檔、prompt 檔、假例子檔"))
    for value in (code, prompt, cases):
        if not Path(value).exists():
            raise ValueError(msg("File not found: {}", "找不到這個檔：{}").format(value))
    from zhiyi.pipeline import passed_functions
    from zhiyi.pipeline import exam
    name = json.loads(Path(cases).read_text(encoding="utf-8"))["函式"]
    front, ready = passed_functions.everything_in_front(Path(cases).resolve().parent, name, prompt)   # 只讀；不寫 送出的/；跟 send 同一批
    fakes_path = Path(cases).resolve().parent / "假的.py"
    fakes = ""
    if fakes_path.exists():
        fakes = fakes_path.read_text(encoding="utf-8")
    result = exam.check(Path(code).read_text(encoding="utf-8"), cases, front, fakes)

    lines = [msg("Trial run (not sent to the local AI, not recorded in 場.jsonl) | code {}",
                 "試跑（沒有送本機 AI，沒有記進 場.jsonl）｜程式 {}").format(Path(code).name)]
    if ready:
        names = msg(", ", "、").join(name for name, _, _ in ready)
        lines.append(msg("Existing functions placed in front: {} (as in send: named in the prompt, and passed)",
                         "放在前面的已有的函式：{}（跟 send 的時候一樣：prompt 有提到名字、而且過了的）").format(names))
    else:
        lines.append(msg("Existing functions placed in front: none", "放在前面的已有的函式：沒有"))
    lines.append(exam.check_text(cases, result).rstrip("\n"))
    for row in result["題"]:
        if not row["對"]:
            lines.append(msg("  {} | arguments: {} | expected: {}", "  {}｜給的參數：{}｜預期：{}").format(row["名字"], json.dumps(row["參數"], ensure_ascii=False), json.dumps(row["預期"], ensure_ascii=False)))
    return "\n".join(lines)




def link_flags(folder_path):
    """12/2：引擎要連的外面的程式庫（libcuda、卡上那一支、CPU 那一支）。寫在那個資料夾的 模式.txt，一行「連：<rustc 的參數>」，
    例「連：-L /usr/lib -l cuda」。參數照空白切，原樣接在 rustc 後面；沒有這一行就什麼都不加。"""
    mode = folder_path / "模式.txt"
    if not mode.exists():
        return []
    flags = []
    for line in mode.read_text(encoding="utf-8").splitlines():
        for head in ("連：", "連:"):
            if line.startswith(head):
                flags += line[len(head):].split()
    return flags


def build_rust(folder_path, start):
    """Rust 的那一支：型別.rs → 每個函式最後一場全過的程式（照第一次送的順序）→ 開始跑的那一段（例 fn main() {...}）接成 <名字>.rs，
    再用 rustc -O 編成 <名字>（一個執行檔）。最後一場沒過的函式不放。交回一行事實，樣子跟 Python 那一支一樣，多一格編譯器說的話。"""
    import subprocess
    from zhiyi.pipeline import passed_functions
    from zhiyi import data_dir
    stages = data_dir.where() / "stages"
    from zhiyi.pipeline import exam
    if (folder_path / "場.jsonl").exists():   # 一支
        parts = [exam.types_text(folder_path)]
        folders = [folder_path]
    else:   # 一個引擎：共用的 型別.rs，加裡面每一支（照第一次送的先後），每一支自己有 型別.rs 的也放
        parts = [(folder_path / "型別.rs").read_text(encoding="utf-8").strip("\n")]
        inside = [(passed_functions.first_time(d), d) for d in folder_path.iterdir() if d.is_dir() and passed_functions.first_time(d) is not None]
        folders = [d for _, d in sorted(inside)]
        for d in folders:
            if (d / "型別.rs").exists():
                parts.append((d / "型別.rs").read_text(encoding="utf-8").strip("\n"))
    placed, skipped = [], {}
    c_texts = {}   # 11/29：C 的支——不接進 .rs，各接成一個 .c（型別.h ＋ 函式），編成小的程式庫連進執行檔
    for one in folders:
        is_c = exam.language_of(one) == "c"
        for name, run in passed_functions.last_runs(one, None).items():
            code_path = stages / run / "寫_code.py"
            if not passed_functions.passed(run):
                skipped[name] = "not passed"
                continue
            if not code_path.exists() or code_path.read_text(encoding="utf-8").strip() == "":
                skipped[name] = "no code"
                continue
            if is_c:
                header = one / "型別.h"
                c_texts.setdefault(one.name, [exam.C_PRELUDE.strip("\n"), header.read_text(encoding="utf-8").strip("\n") if header.exists() else ""])
                c_texts[one.name].append(code_path.read_text(encoding="utf-8").strip("\n"))
            else:
                parts.append(code_path.read_text(encoding="utf-8").strip("\n"))
            placed.append(name)
    if start != "":
        parts.append(start)
    out_path = folder_path / (folder_path.name + ".rs")
    out_path.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    facts = {"written": str(out_path), "placed": placed, "skipped": skipped}
    c_flags, c_said = [], ""
    for k, (part_name, pieces) in enumerate(c_texts.items()):   # 每一支 C 的：寫成 <引擎>_<那一支>.c，gcc 編、ar 包成 lib，rustc 連進來
        c_path = folder_path / "{}_{}.c".format(folder_path.name, part_name)
        c_path.write_text("\n\n".join(p for p in pieces if p) + "\n", encoding="utf-8")
        facts.setdefault("c_written", []).append(str(c_path))
        if start != "":
            obj = folder_path / ".c_build"
            obj.mkdir(exist_ok=True)
            done_c = subprocess.run(["gcc"] + exam.C_BUILD.split() + ["-c", str(c_path), "-o", str(obj / "judge1c_{}.o".format(k))], capture_output=True, text=True)
            c_said += done_c.stderr
            subprocess.run(["ar", "rcs", str(obj / "libjudge1c_{}.a".format(k)), str(obj / "judge1c_{}.o".format(k))], capture_output=True, text=True)
            c_flags += ["-l", "static=judge1c_{}".format(k)]
    if c_flags:
        c_flags = ["-L", "native={}".format(folder_path / ".c_build")] + c_flags
    if start != "":   # 有開始跑的那一段才編得成執行檔
        place, names = exam.crates_of(folder_path)
        extra = (exam.crate_flags(place, names, str(place)) if place is not None else []) + c_flags + link_flags(folder_path)
        done = subprocess.run(["rustc", "--edition", "2021", "-O"] + extra + [str(out_path), "-o", str(folder_path / folder_path.name)],
                              capture_output=True, text=True, cwd=str(folder_path))
        facts["binary"] = str(folder_path / folder_path.name) if done.returncode == 0 else None
        facts["rustc"] = done.stderr.strip()[-3000:]
        if c_said.strip():
            facts["gcc"] = c_said.strip()[-3000:]
    return json.dumps(facts, ensure_ascii=False)


def run_build(arguments):
    """把 judge1.0 做完的一支 py 接成一個跑得起來的 .py 檔，寫在那支 py 的資料夾裡（檔名＝資料夾的名字）。
    做事的是 tools/judge1/assemble_py.py——它自己就是用 judge1.0 那一頁做出來的（Opus 設計、DeepSeek 寫，11/24；
    來源在外面的 py工作/assemble_py，這裡放的是它拼出來的那一份，沒有手改）。這個函式只接線：放每一場的資料夾在哪、寫到哪。
    原樣交回它印的那一行事實（寫到哪、放了哪幾個函式、哪幾個沒放和原因）。"""
    import subprocess
    folder, start = arguments.get("folder"), arguments.get("start")
    if not isinstance(folder, str) or folder == "" or not isinstance(start, str):
        raise ValueError(msg('build needs two things: the py folder, and the start line at the bottom (give "" for none)',
                             'build 要兩樣：py 的資料夾、最底下開始跑的那一行（不要開始那一行就給空的字 ""）'))
    folder_path = Path(folder).expanduser().resolve()
    is_engine = (folder_path / "型別.rs").exists() and any((d / "場.jsonl").exists() for d in folder_path.iterdir() if d.is_dir())
    if not (folder_path / "場.jsonl").exists() and not is_engine:
        raise ValueError(msg("This folder has no 場.jsonl (no function has been sent yet): {}",
                             "這個資料夾沒有 場.jsonl（還沒有函式送過）：{}").format(folder_path))
    _kp_mod().check_ready_to_build(folder_path)
    from zhiyi import data_dir
    from zhiyi.pipeline import exam
    lang = exam.language_of(folder_path)
    if lang == "rust":
        return build_rust(folder_path, start)
    if lang in ("typescript", "go"):
        import hashlib
        import time
        from zhiyi.pipeline import passed_functions
        ext, shared_name = (".ts", "types.ts") if lang == "typescript" else (".go", "types.go")
        shared_path = folder_path / shared_name
        parts = [shared_path.read_text(encoding="utf-8").rstrip()] if shared_path.is_file() else []
        placed, skipped = [], []
        stages_dir = data_dir.where() / "stages"
        for fn_name, run_tag in passed_functions.last_runs(folder_path, None).items():
            cpath = stages_dir / run_tag / "寫_code.py"
            if passed_functions.passed(run_tag) and cpath.is_file():
                parts.append(cpath.read_text(encoding="utf-8").strip())
                placed.append(fn_name)
            else:
                skipped.append({"fn": fn_name, "reason": "not passed"})
        if start != "":
            parts.append(start)
        assembled = "\n\n".join(p for p in parts if p) + "\n"
        if lang == "go":
            import re
            needed = [
                f'"{pkg}"'
                for pkg in ("fmt", "maps", "math", "regexp", "slices", "sort", "strconv", "strings")
                if re.search(rf"\b{pkg}\.", assembled) and f'"{pkg}"' not in assembled
            ]
            if needed:
                imp_blk = "import (\n" + "\n".join(f"\t{i}" for i in needed) + "\n)"
                assembled = re.sub(r"(?m)^(package\s+\w+\s*)$", r"\1\n\n" + imp_blk, assembled, count=1)
        out_path = folder_path / (folder_path.name + ext)
        out_path.write_text(assembled, encoding="utf-8")
        manifest = {
            "unit": folder_path.name,
            "file": out_path.name,
            "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest(),
            "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        (folder_path / ".build_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return json.dumps({"written": str(out_path), "placed": placed, "skipped": skipped}, ensure_ascii=False)
    out_path = folder_path / (folder_path.name + ".py")
    command = [sys.executable, "-m", "zhiyi.pipeline.assemble_py", str(folder_path), str(data_dir.where() / "stages"), str(out_path)]
    if start != "":
        command.append(start)
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode != 0:
        raise ValueError((done.stdout + done.stderr).rstrip("\n"))
    # 自動補齊跨單元 Python import（支援 import <unit> 與 from <unit> import <fn/const>）
    import ast
    import re
    from zhiyi.pipeline import passed_functions
    body_txt = out_path.read_text(encoding="utf-8")
    auto_imports = []
    for up_dir in passed_functions.earlier_parts(folder_path):
        if exam.language_of(up_dir) != "python" or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", up_dir.name):
            continue
        if re.search(rf"\b{re.escape(up_dir.name)}\s*\.", body_txt):
            auto_imports.append(f"import {up_dir.name}")
        up_syms = [fn_n for fn_n, _, _ in passed_functions.part_functions(up_dir)]
        if (up_dir / "import.txt").is_file():
            try:
                for node in ast.parse((up_dir / "import.txt").read_text(encoding="utf-8")).body:
                    if isinstance(node, ast.Assign):
                        up_syms.extend(t.id for t in node.targets if isinstance(t, ast.Name))
            except SyntaxError:
                pass
        used_syms = [
            s for s in dict.fromkeys(up_syms)
            if re.search(rf"(?<!\.)\b{re.escape(s)}\b", body_txt) and not re.search(rf"^\s*(?:def\s+{re.escape(s)}\b|{re.escape(s)}\s*=)", body_txt, re.M)
        ]
        if used_syms:
            auto_imports.append(f"from {up_dir.name} import {', '.join(used_syms)}")
    if auto_imports:
        lines = body_txt.splitlines()
        ins_at = 0
        while ins_at < len(lines) and (lines[ins_at].startswith(("import ", "from ")) or not lines[ins_at].strip()):
            ins_at += 1
        while ins_at > 0 and not lines[ins_at - 1].strip():
            ins_at -= 1
        missing_imps = [imp for imp in auto_imports if imp not in lines]
        if missing_imps:
            out_path.write_text("\n".join(lines[:ins_at] + missing_imps + lines[ins_at:]) + "\n", encoding="utf-8")
    import hashlib
    import time
    manifest = {
        "unit": folder_path.name,
        "file": out_path.name,
        "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest(),
        "audit_verdict": "PASS",
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (folder_path / ".build_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return done.stdout.rstrip("\n")


def run_design(arguments):
    """judge1.0 第 2 步寫完：系統把它從 設計.md 讀到的事實印給設計的 agent 看，再問四個問題（tools/judge1/看設計.py）。不擋、不記。"""
    folder = arguments.get("folder")
    if not isinstance(folder, str) or folder == "":
        raise ValueError(msg("folder needs the py folder (with the spec and the design file)",
                             "folder 要給這支 py 的資料夾（裡面有 原話.md 和 設計.md）"))
    from zhiyi.pipeline import design_mirror
    return design_mirror.look(folder)


def _kp_mod():
    from zhiyi.pipeline import keypoints
    return keypoints


def product_guard(arguments, action):
    import subprocess
    repo = Path(arguments["repo"]).expanduser().resolve()
    from zhiyi.guard import guard as _guard_module
    guard = Path(_guard_module.__file__).resolve()   # 原 tools/product_guard/guard.py（#15）
    if action == "review" and "unit" in arguments:
        from zhiyi.cli import review_entry as _review_entry
        entry = Path(_review_entry.__file__).resolve()
        unit_path = str(Path(arguments["unit"]).expanduser().resolve())
        cmd = [sys.executable, "-P", str(entry), unit_path]
    else:
        cmd = [sys.executable, "-P", str(guard), action]
        if "unit" in arguments:
            cmd.append(str(Path(arguments["unit"]).expanduser().resolve()))
    try:
        done = subprocess.run(cmd, cwd=repo, text=True, capture_output=True)
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    if done.returncode:
        raise ValueError(done.stderr.strip())
    return done.stdout.strip()


def run_check_prep(arguments):
    """第 1 站檢查點：比對產品驗收.json 並檢查施工準備，過關才准開 Architect。"""
    return _kp_mod().check_prep(arguments.get("folder", ""))


def run_compare_save(arguments):
    """Architect 事前 compare 門檻：量草稿 A 與 B，超線直接紅燈擋下，過線自動存入 compare紀錄.json 並更新 設計.md。"""
    return _kp_mod().compare_save(
        arguments.get("folder", ""),
        arguments.get("fn", ""),
        arguments.get("a", ""),
        arguments.get("b", ""),
    )


def run_scaffold_prompts(arguments):
    """System Helper：從 設計.md 自動產生標準 4 段式 prompt_<fn>.txt 骨架。"""
    return _kp_mod().scaffold_prompts(arguments.get("folder", ""))


def run_skill(arguments):
    """List the bundled skills and templates, or print one (works after a plain `pip install zhiyi`)."""
    from zhiyi import skill_files
    from zhiyi.config import get_lang
    name = str(arguments.get("name") or "").strip()
    if not name:
        rows = skill_files.list_skills()
        width = max((len(n) for n, _ in rows), default=0)
        head = msg("Bundled skills and templates (print one with `zhiyi skill <name>`):",
                   "內建 skill 與範本（用 `zhiyi skill <名稱>` 印出內容）：")
        return "\n".join([head] + [f"  {n:<{width}}  {d}" for n, d in rows])
    path = skill_files.find_skill(name, get_lang())
    if path is None:
        raise ValueError(msg(f"Unknown skill: {name}. Run `zhiyi skill` to list them.",
                             f"找不到 skill：{name}。執行 `zhiyi skill` 列出全部。"))
    return path.read_text(encoding="utf-8").rstrip("\n")


def run_cost(arguments):
    from zhiyi import cost_log
    folder = str(arguments.get("folder") or ".").strip() or "."
    summary = cost_log.summarize_cost(folder)
    return cost_log.format_cost_report(summary)


def run_check_repo(arguments):
    """Step 0 deterministic repo checks: complexity_ratchet, zhiyienv, and zhiyilink."""
    from zhiyi.guard import repo_checks
    repo = str(arguments.get("repo") or ".").strip() or "."
    as_json = bool(arguments.get("json")) or repo == "--json"
    if repo == "--json":
        repo = "."
    report = repo_checks.run_repo_checks(repo)
    rendered = repo_checks.format_repo_checks(report, as_json=as_json)
    if not report["passed"]:
        raise ValueError(rendered)
    return rendered


def run_check_design(arguments):
    """第 2 站檢查點：檢查 設計.md 單一格式、法、需求覆蓋、compare 門檻、標準 Prompt 與三語言 precheck，過關才放行給 Code Builder。"""
    return _kp_mod().check_design(arguments.get("folder", ""))


def run_precheck(arguments):
    """三語言空殼預檢（Rust / Python / C）：0.3 秒驗證所有 cases_*.json 的語法與型別。"""
    return _kp_mod().precheck_all(arguments.get("folder", ""))


def run_build_unit(arguments):
    """單一軌道批次建置整支單元：強制先過 check-design 與鎖定「法」→ 批次寫碼＋就地自修 → 記錄設計快照 → 檢查簡單分數與 compare 事後落差。"""
    import subprocess
    folder_str = arguments.get("folder", "")
    if not isinstance(folder_str, str) or folder_str == "":
        raise ValueError(msg("folder needs the unit folder", "folder 要給這支單元的資料夾"))
    folder = Path(folder_str).expanduser().resolve()
    kp = _kp_mod()
    from zhiyi.pipeline import function_list

    # 1. 第 2 站放行門檻（KP2a 靜態預檢 + KP2b 審查指紋鎖）
    gate_msg = kp.check_design(folder)
    audit_msg = kp.check_audit_pass(folder)
    gate_msg = f"{gate_msg}\n{audit_msg}"

    # 2. 鎖定「法」（函式清單）——消滅雙軌繞過法的漏洞
    ok_law, law_said = function_list.check(folder)
    if not ok_law:
        raise ValueError(law_said)

    # 3. 統一單一軌道執行（透過 送.sh 走 Direct Code Builder，失敗即停，與 harness send 共用模型表）
    todo_fns = kp.list_needs_rebuild(folder)
    core_lines = []
    failed_rc = 0
    for fn_name in todo_fns:
        p_file = folder / f"prompt_{fn_name}.txt"
        c_file = folder / f"cases_{fn_name}.json"
        done = subprocess.run(["bash", str(SEND), str(p_file), str(c_file)], capture_output=True, text=True, env={**os.environ, "ZHIYI_PYTHON": sys.executable})
        out_txt = (done.stdout + done.stderr).rstrip("\n")
        if done.returncode == 2:
            # send.sh stopped before calling any model (missing setup, unknown Builder, missing file):
            # a setup problem, not a design failure, so it does not go through the failure routing.
            raise ValueError("\n".join(p for p in (gate_msg, *core_lines) if p) + "\n" + msg(
                f"SETUP {fn_name}: {out_txt or 'the Builder could not start'}\n"
                "Nothing was built: fix the Builder setup (zhiyi doctor), then run build-unit again.",
                f"SETUP {fn_name}：{out_txt or 'Builder 無法啟動'}\n"
                "沒有建置任何函式：請先修好 Builder 設定（zhiyi doctor），再重跑 build-unit。"))
        if done.returncode != 0:
            failed_rc = done.returncode
            last = out_txt.splitlines()[-1] if out_txt else "build failed"
            core_lines.append(f"FAIL {fn_name}: {last}")
            if out_txt != last:
                core_lines.append(out_txt)
            break
        core_lines.append(f"OK {fn_name}")
    core_out = "\n".join(core_lines) if core_lines else msg("No function needs rebuilding (all are within the limits)",
                                                               "無需重建的函式（全已過線）")

    # 4. 記錄通過函式的設計快照（防設計改後未重送）
    from zhiyi import paths as zhiyi_paths
    parsed = kp.parse_design_md(zhiyi_paths.find_design(folder).read_text(encoding="utf-8"), strict=False)
    record_path = folder / SENT_DESIGN
    sent = json.loads(record_path.read_text(encoding="utf-8")) if record_path.exists() else {}
    for fn in parsed["functions"]:
        sent[fn["name"]] = fn["raw_section"]
    record_path.write_text(json.dumps(sent, ensure_ascii=False, indent=1), encoding="utf-8")

    # 5. 第 4 站事後對帳：檢查實際簡單分數是否超線、以及與 compare 預估是否有落差
    drift = kp.check_post_drift(folder)
    out_parts = [gate_msg, core_out]
    if drift["lines"]:
        out_parts.extend(drift["lines"])

    if failed_rc != 0:
        failed_fns = []
        for line in core_out.splitlines():
            s = line.strip()
            if s.startswith("FAIL ") and ":" in s:
                fn_part, err_part = s[5:].split(":", 1)
                failed_fns.append((fn_part.strip(), err_part.strip()))
        out_parts.append(kp.diagnose_failure(folder, failed_fns, drift))
        raise ValueError("\n".join(p for p in out_parts if p))

    if drift["over_limit"]:
        out_parts.append("GATE=BlockedGate (simplicity score over limit)")
        out_parts.append(kp.diagnose_failure(folder, [], drift))
        raise ValueError("\n".join(p for p in out_parts if p))

    return "\n".join(p for p in out_parts if p)


def run_architect(arguments):
    folder = arguments.get("folder") or ""
    extra = (arguments.get("options") or "").strip()
    if not folder:
        raise ValueError(msg("architect needs a unit folder", "architect 需要單元資料夾"))
    import shlex
    import subprocess
    try:
        extra_args = shlex.split(extra)
    except ValueError:   # free-text notes from an MCP client, e.g. an unmatched apostrophe in "the audit's"
        extra_args = extra.split()
    cmd = [sys.executable, "-m", "zhiyi.pipeline.architect_direct", folder] + extra_args
    done = subprocess.run(cmd, capture_output=True, text=True)
    out = (done.stdout + done.stderr).rstrip("\n")
    if done.returncode != 0:
        raise ValueError(out or msg("architect failed", "architect 執行失敗"))
    return out


def run_audit(arguments):
    folder = arguments.get("folder") or ""
    extra = (arguments.get("options") or "").strip()
    if not folder:
        raise ValueError(msg("audit needs a unit folder", "audit 需要單元資料夾"))
    import shlex
    import subprocess
    try:
        extra_args = shlex.split(extra)
    except ValueError:
        extra_args = extra.split()
    cmd = [sys.executable, "-m", "zhiyi.pipeline.audit_kp", folder] + extra_args
    done = subprocess.run(cmd, capture_output=True, text=True)
    out = (done.stdout + done.stderr).rstrip("\n")
    if done.returncode != 0:
        raise ValueError(out or msg("audit did not pass (FLAG)", "audit 未通過（FLAG）"))
    return out


def run_audit_product(arguments):
    repo = arguments.get("repo") or "."
    from zhiyi.pipeline import product_audit
    report = product_audit.run_product_audit(repo)
    return json.dumps(report, ensure_ascii=False, indent=2)


def run_scout_tool(arguments):
    """呼叫本機 Gemma 4 12B Scout 探勘副手：隨叫隨開、閒置自動歸還 3060、逐字驗收行號。"""
    query = arguments.get("query")
    files = arguments.get("files")
    if not isinstance(query, str) or not query.strip() or not isinstance(files, str) or not files.strip():
        raise ValueError(msg("scout needs two things: the question to check, and the target files (comma or space separated, globs allowed)",
                             "scout 要兩樣：查證問題、目標檔案清單（逗號或空白分隔，可含 glob）"))
    from zhiyi.scout import scout
    return scout.run_scout(query, files)


def run_compress_tool(arguments):
    """呼叫本機 Gemma 4 12B Compressor 產出產品開工狀態交接卡（現況卡.md）。"""
    folder = arguments.get("folder")
    if not isinstance(folder, str) or not folder.strip():
        raise ValueError(msg("compress needs one argument: the product folder (e.g. ~/products/my-app)",
                             "compress 要一個參數：產品資料夾（例 ~/products/my-app）"))
    pdir = Path(folder).expanduser().resolve()
    if not pdir.is_dir():
        raise ValueError(msg("Product folder not found: {}", "找不到產品資料夾：{}").format(pdir))
    from zhiyi.scout import compressor
    return compressor.compress_product(pdir, None, pdir / "現況卡.md")


def run_gate_tool(arguments):
    """呼叫 Gatekeeper / Overall Auditor：log（失敗 log 濾網）、diff（git diff 紅線初審）或 map（進 KP1 前審 structure_map.md）。"""
    mode = arguments.get("mode")
    target = arguments.get("target")
    if mode not in ("log", "diff", "map") or not isinstance(target, str) or not target.strip():
        raise ValueError(msg("gate needs two things: the mode (log, diff or map) and the target (a test command, a product folder or structure_map.md)",
                             "gate 要兩樣：模式（log、diff 或 map）、目標（測試指令、產品資料夾或 structure_map.md）"))
    from zhiyi.scout import gate
    if mode == "log":
        return gate.run_gate_log(target)
    if mode == "map":
        return gate.run_gate_map(target)
    return gate.run_gate_diff(target)


def run_status_tool(arguments):
    """產出多產品標準 3 層狀態 JSON（Product → Units[] → Stages[6] ＋ Doctor ＋ Hardware）。"""
    import shlex
    from zhiyi import status_io
    raw = str(arguments.get("repos") or "").strip()
    paths = shlex.split(raw) if raw else None
    return json.dumps(status_io.collect_status(paths), ensure_ascii=False, indent=2)


def run_board_tool(arguments):
    """啟動本機跨平台 Harness Board 網頁伺服器（預設 127.0.0.1:8765，加 --lan 開放區網／Tailscale）。"""
    import shlex
    import subprocess
    raw = str(arguments.get("options") or "").strip()
    extra = shlex.split(raw) if raw else []
    done = subprocess.run([sys.executable, "-m", "zhiyi.board.server", *extra])
    if done.returncode != 0:
        raise ValueError(msg("zhiyi board exited with code {}", "harness board 結束碼 {}").format(done.returncode))
    return ""


def run_doctor_tool(arguments):
    """環境一鍵健檢（Python / git / ruff / zhiyi.toml / data_dir / 4 模型槽 / product_guard）。"""
    import shlex
    from zhiyi import doctor as zhiyi_doctor
    raw = str(arguments.get("options") or "").strip()
    parts = shlex.split(raw) if raw else []
    as_json = "--json" in parts
    paths = [p for p in parts if p != "--json"]
    report = zhiyi_doctor.run_doctor(paths or None)
    text = json.dumps(report, ensure_ascii=False, indent=2) if as_json else zhiyi_doctor.format_doctor(report)
    if not report["ok"]:
        raise ValueError(text)
    return text


def run_init_product_tool(arguments):
    """一鍵建立 Zhiyi 標準產品骨架（結構圖.md、產品驗收.json、py工作/、舊摘要/、AGENTS.md、product_guard hook）。"""
    from zhiyi import init_product as zhiyi_init
    folder = str(arguments.get("folder") or "").strip()
    if not folder:
        raise ValueError(msg("init-product needs the product folder path", "init-product 需要指定產品資料夾路徑"))
    return zhiyi_init.format_result("init-product OK", zhiyi_init.init_product(folder))


def run_init_unit_tool(arguments):
    """一鍵建立標準單元骨架（原話.md、模式.txt、import.txt、外面/），開箱即過 KP1 check-prep。"""
    from zhiyi import init_product as zhiyi_init
    folder = str(arguments.get("folder") or "").strip()
    if not folder:
        raise ValueError(msg("init-unit needs the unit folder path", "init-unit 需要指定單元資料夾路徑"))
    return zhiyi_init.format_result("init-unit OK", zhiyi_init.init_unit(folder))


def run_lang_tool(arguments):
    """檢視可選語言清單，或切換 CLI 與 Board 預設語系（en / zh-TW）。"""
    from zhiyi import config as zhiyi_config
    wanted = str(arguments.get("lang") or "").strip()
    if not wanted:
        cur = zhiyi_config.get_lang()
        lines = [
            f"Current language / 目前語系: {cur} ({zhiyi_config.SUPPORTED_LANGS.get(cur, cur)})",
            "Available languages / 可選語系:",
        ]
        for code, label in zhiyi_config.SUPPORTED_LANGS.items():
            mark = "*" if code == cur else " "
            lines.append(f"  [{mark}] {code:<6} {label}")
        lines.append("Switch / 切換: zhiyi lang en  |  zhiyi lang zh-TW")
        return "\n".join(lines)
    canonical, cfg_path = zhiyi_config.set_lang(wanted)
    if canonical == "zh-TW":
        return f"已切換語系為 {canonical}（繁體中文），設定已寫入：{cfg_path}"
    return f"Switched language to {canonical} (English). Saved to: {cfg_path}"


def run_models_tool(arguments):
    """查看各角色目前用哪個模型，或一行切換預設（claude-cli / openai / ollama …）。"""
    from zhiyi import models as zhiyi_models
    return zhiyi_models.run(str(arguments.get("options") or ""))


def run_rules_tool(arguments):
    """查看、調整或一鍵回復專案的紀律層級規則（strict / guarded_limit / shell / sandbox）。"""
    import shlex
    from zhiyi import config as zhiyi_config
    from zhiyi import rules as zhiyi_rules
    raw = str(arguments.get("options") or "").strip()
    parts = shlex.split(raw) if raw else []
    as_json = "--json" in parts
    parts = [p for p in parts if p != "--json"]
    lang = zhiyi_config.get_lang()

    if not parts:
        data = zhiyi_rules.inspect_rules()
    elif parts[0] == "reset":
        repo = parts[1] if len(parts) > 1 else None
        data = zhiyi_rules.reset_rules(repo)
    elif parts[0] == "set":
        if len(parts) < 3:
            raise ValueError(
                "Usage: zhiyi rules set <strict|guarded_limit|shell|sandbox> <value> [repo]"
                if lang != "zh-TW"
                else "用法：zhiyi rules set <strict|guarded_limit|shell|sandbox> <值> [repo]"
            )
        repo = parts[3] if len(parts) > 3 else None
        data = zhiyi_rules.set_rule(parts[1], parts[2], repo)
    else:
        data = zhiyi_rules.inspect_rules(parts[0])
    return json.dumps(data, ensure_ascii=False, indent=2) if as_json else zhiyi_rules.format_rules(data)


def _parse_scope_cli_args(parts: list[str]) -> tuple[list[str], list[str], str, Path | None]:
    allow: list[str] = []
    forbid: list[str] = []
    note = ""
    repo: Path | None = None
    i = 0
    while i < len(parts):
        tok = parts[i]
        if tok == "--allow" and i + 1 < len(parts):
            allow.extend(x.strip() for x in parts[i + 1].split(",") if x.strip())
            i += 2
        elif tok == "--forbid" and i + 1 < len(parts):
            forbid.extend(x.strip() for x in parts[i + 1].split(",") if x.strip())
            i += 2
        elif tok in ("--note", "--reason") and i + 1 < len(parts):
            note = parts[i + 1]
            i += 2
        elif tok == "--repo" and i + 1 < len(parts):
            repo = Path(parts[i + 1])
            i += 2
        elif not tok.startswith("-"):
            repo = Path(tok)
            i += 1
        else:
            raise ValueError(f"[SCOPE] Unknown option: {tok}")
    return allow, forbid, note, repo


def run_scope_tool(arguments):
    """Manage per-worktree change-boundary lock (`zhiyi scope set|check|show|clear`)."""
    import shlex
    from zhiyi.guard import scope as guard_scope

    raw = (arguments.get("options") or "").strip()
    parts = shlex.split(raw) if raw else []
    as_json = "--json" in parts
    parts = [p for p in parts if p != "--json"]
    sub = parts[0].lower() if parts else "show"
    rest = parts[1:] if parts else []

    if sub == "set":
        allow, forbid, note, repo = _parse_scope_cli_args(rest)
        data = guard_scope.set_scope(allow=allow, forbid=forbid, note=note, repo=repo)
        if as_json:
            return json.dumps(data, ensure_ascii=False, indent=2)
        return f"Scope lock active ({data['scope_file']})\n  allow : {data['allow']}\n  forbid: {data['forbid']}"
    if sub == "check":
        _, _, _, repo = _parse_scope_cli_args(rest)
        data = guard_scope.check_working_scope(repo=repo)
        if as_json:
            out = json.dumps(data, ensure_ascii=False, indent=2)
            if not data["ok"]:
                raise ValueError(out)
            return out
        if not data["active"]:
            return "Scope check: PASS (no active scope lock)"
        if not data["ok"]:
            raise ValueError(guard_scope._format_violation_msg("[FLAG]", data))
        return f"Scope check: PASS ({len(data['touched'])} changed file(s) within boundary)"
    if sub == "clear":
        _, _, reason, repo = _parse_scope_cli_args(rest)
        data = guard_scope.clear_scope(reason=reason, repo=repo)
        if as_json:
            return json.dumps(data, ensure_ascii=False, indent=2)
        return "[FLAG] Scope lock cleared (audit event recorded)." if data["cleared"] else "No active scope lock to clear."
    if sub == "show":
        _, _, _, repo = _parse_scope_cli_args(rest)
        active = guard_scope.load_scope(repo=repo)
        alerts = guard_scope.recent_alerts(repo=repo)
        payload = {"active": active is not None, "scope": active, "alerts": alerts}
        if as_json:
            return json.dumps(payload, ensure_ascii=False, indent=2)
        if not active:
            return f"Scope lock: inactive (recent alerts: {len(alerts)})"
        return (
            f"Scope lock: ACTIVE ({active['scope_file']})\n"
            f"  allow : {active['allow']}\n"
            f"  forbid: {active['forbid']}\n"
            f"  alerts: {len(alerts)}"
        )
    raise ValueError("Usage: zhiyi scope <set|check|show|clear> [--allow p1,p2] [--forbid p3] [--repo path] [--json]")


TOOLS = [   # 一個工具一列：名字、參數的順序（shell 的門用）、一句（門列清單用）、給 Claude 看的說明、參數的格子、做事的函式
    {
        "name": "product-status", "參數": ["repo"], "一句": "產品本次提交的結構判定與工作目錄待接受的變更",
        "description": "顯示 Git 產品的結構驗證紀錄與尚未提交的檔案。",
        "inputSchema": {"type": "object", "properties": {"repo": {"type": "string", "description": "產品 repo"}},
                        "required": ["repo"]},
        "function": lambda args: product_guard(args, "status"),
    },
    {
        "name": "product-review", "參數": ["repo", "unit"], "一句": "對精確的暫存版本登記產品實跑與結構驗證",
        "description": "核對產品案例、單元歸屬與這次 Git 暫存變更，通過後放行該版本。",
        "inputSchema": {"type": "object", "properties": {"repo": {"type": "string", "description": "產品 repo"},
                        "unit": {"type": "string", "description": "結構驗證單元資料夾"}}, "required": ["repo", "unit"]},
        "function": lambda args: product_guard(args, "review"),
    },
    {
        "name": "check-repo", "參數": ["repo"], "一句": "執行整包 repo 的 0-LLM 確定性檢查（complexity_ratchet / zhiyienv / zhiyilink）",
        "description": "在本地或 PR 前跑完所有已啟用的 repo 層級確定性工具（complexity_ratchet、zhiyienv、zhiyilink）；任一失敗即擋下。",
        "inputSchema": {"type": "object", "properties": {"repo": {"type": "string", "description": "repo 路徑（預設當前目錄）"},
                        "json": {"type": "boolean", "description": "是否輸出 JSON"}}, "required": []},
        "function": run_check_repo,
    },
    {
        "name": "report",
        "參數": ["run"],
        "一句": "一場本機模型跑完的事實報告：自問句數、結果、沒過的每一題、程式、簡單分數、檢查、用量",
        "description": (
            "一場 Builder（本機或雲端模型）跑完的事實報告。要知道一場跑得怎樣，叫這個，不用自己去開 stages 底下的 json。"
            "交回固定的格子：自問句數、哪個 def 和模型、結果（全過了沒、假例子幾題、幾輪、幾秒、為什麼停）、"
            "沒過的每一題（題名、預期、實際）、程式整份、簡單分數、規則和計畫的檢查、系統推了什麼、用量、旗子。"
            "只有事實，沒有原因；沒有紀錄的格子寫「沒有紀錄」。不含推理原文。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"run": {"type": "string", "description": "場名：stages 底下的資料夾名，例 fo5q-fl-a-1"}},
            "required": ["run"],
        },
        "function": run_report,
    },
    {
        "name": "py",
        "參數": ["folder"],
        "一句": "一支 py 的報告（judge1.0）：整份（原話和要求｜每個函式的結果和本機 AI 寫的程式｜整支）寫進那支 py 的資料夾的 報告.txt，畫面只印每個函式的成績",
        "description": (
            "judge1.0 做的一支 py 的報告，給 Human Owner 看的那一份。給這支 py 的資料夾（裡面有 原話.md 和 送.sh 記的 場.jsonl）。"
            "交回三段：原話和要求（原話.md 整份）、每個送過本機 AI 的函式（送了幾次、最後一次的結果、自問句數、程式、簡單分數）、"
            "整支接起來的程式。只有事實；沒有紀錄的寫「沒有紀錄」。整份寫進資料夾的 報告.txt，交回的只有每個函式的成績和那個檔的路徑。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "py 的資料夾：裡面有 原話.md 和 場.jsonl 的那個資料夾"}},
            "required": ["folder"],
        },
        "function": run_py_report,
    },
    {
        "name": "build",
        "參數": ["folder", "start"],
        "一句": "把一支做完的 py 接成一個跑得起來的 .py 檔，寫在它的資料夾裡；印出放了哪幾個函式、哪幾個沒放",
        "description": (
            "judge1.0 做完的一支 py：每個函式最後一場全過的程式，照第一次送的順序接成一個 .py 檔（import 放最上面），"
            "寫到 <py 的資料夾>/<資料夾的名字>.py。最後一場沒過的函式不放，交回名字和原因。"
            '最底下開始跑的那一行由你給（例："main(sys.argv)"）；不要就給空的字 ""。'
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "py 的資料夾：裡面有 場.jsonl 和 import.txt 的那個資料夾"},
                           "start": {"type": "string", "description": "開始那一行：最底下開始跑的那一行，不要就給空的字"}},
            "required": ["folder", "start"],
        },
        "function": run_build,
    },
    {
        "name": "design",
        "參數": ["folder"],
        "一句": "設計寫完看一下（judge1.0 第 2 步）：系統讀到哪幾個函式、原話的每一條要求誰負責，和四個問題。不擋",
        "description": (
            "judge1.0 第 2 步，設計 py 的 agent 寫完 設計.md 以後叫。系統印它讀到的事實：讀到哪幾個函式、"
            "原話.md 的範圍和每一條要求（請你寫明是哪個函式在負責），再問四個問題。沒有過或不過，不擋任何東西；照你的判斷改，改了可以再叫。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "py 的資料夾：裡面有 原話.md 和 設計.md 的那個資料夾"}},
            "required": ["folder"],
        },
        "function": run_design,
    },
    {
        "name": "try",
        "參數": ["code", "prompt", "cases"],
        "一句": "拿你手上的一段程式跑假例子，不送本機 AI（送以前看假例子分不分得出對和錯）",
        "description": (
            "judge1.0 第 3～4 步：送本機 AI 以前，拿一段程式（你寫的、或故意寫錯的）跑這個函式的假例子，交回幾題對、沒過的每一題給了什麼。"
            "跟 send 考的時候同一條路：import.txt、這支 py 已經寫好的函式、假的.py 都由系統接上，程式檔裡只要放這個函式。不送本機 AI、不記 場.jsonl。幾秒。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "程式檔：要拿來跑的那一段程式（一個 .py 檔）"},
                           "prompt": {"type": "string", "description": "prompt 檔：這個函式的 prompt"},
                           "cases": {"type": "string", "description": "假例子檔：這個函式的假例子（json）"}},
            "required": ["code", "prompt", "cases"],
        },
        "function": run_try,
    },
    {
        "name": "compare",
        "參數": ["a", "b"],
        "一句": "拿兩個程式草稿檔直接量簡單分數並排比較（支援 .py/.rs/.c，定案前比哪種基本結構更簡單）",
        "description": (
            "judge1.0 第 2 步：設計 py 定案前，對拿不準的核心函式寫兩種最基本的草稿（例如 if 鏈 vs 查表、合在一起 vs 拆兩段），"
            "用這個工具直接量兩邊的路數、巢狀、行數和結構並排比較。不編譯、不送模型、不鎖函式清單。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"a": {"type": "string", "description": "做法A：第一個程式草稿檔（.py/.rs/.c）"},
                           "b": {"type": "string", "description": "做法B：第二個程式草稿檔（.py/.rs/.c）"}},
            "required": ["a", "b"],
        },
        "function": run_compare,
    },
    {
        "name": "send",
        "參數": ["prompt", "cases"],
        "一句": "把一個函式的 prompt 送給本機 AI，拿假例子跑，印出這一場的報告（judge1.0 第 4 步）",
        "description": (
            "judge1.0 第 4 步：把一個函式的 prompt 和假例子送給本機 AI 寫，系統拿假例子跑，交回這一場的事實報告。"
            "prompt 檔和假例子檔放在這支 py 的資料夾（旁邊要有 設計.md 和 import.txt）。函式清單對不上、別的模型在用顯卡，會不送並說原因。要等本機 AI 寫完，幾十秒到十幾分鐘。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"prompt": {"type": "string", "description": "prompt 檔：這個函式的 prompt"},
                           "cases": {"type": "string", "description": "假例子檔：這個函式的假例子（json）"}},
            "required": ["prompt", "cases"],
        },
        "function": run_send,
    },
    {
        "name": "check-prep",
        "參數": ["folder"],
        "一句": "交工檢查：比對產品案例的預期與交付，再驗施工準備",
        "description": "judge1.0 第 1 站放行門檻：檢查 結構圖.md 4 大段與單元無循環依賴、原話.md 3 段與編號要求、已宣告的外面/ 樣本，並比對結構圖旁的產品驗收.json。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "單元資料夾：裡面有 原話.md 的那個資料夾"}},
            "required": ["folder"],
        },
        "function": run_check_prep,
    },
    {
        "name": "compare-save",
        "參數": ["folder", "fn", "a", "b"],
        "一句": "Architect 事前 compare 門檻：量草稿 A 與 B，超線紅燈擋下，過線存入 compare紀錄.json 並更新 設計.md",
        "description": "judge1.0 第 2 站事前門檻：對指定函式的兩種草稿量簡單分數，兩邊都超線就擋下，過線自動記錄預估分數供事後與實際程式碼對帳。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folder": {"type": "string", "description": "單元資料夾：這支單元的資料夾"},
                "fn": {"type": "string", "description": "函式名：正在比較結構的函式名"},
                "a": {"type": "string", "description": "草稿A：做法 A 程式檔路徑"},
                "b": {"type": "string", "description": "草稿B：做法 B 程式檔路徑"},
            },
            "required": ["folder", "fn", "a", "b"],
        },
        "function": run_compare_save,
    },
    {
        "name": "scaffold-prompts",
        "參數": ["folder"],
        "一句": "System 幫手：從標準 設計.md 自動生出每個函式的 4 段式 prompt_<fn>.txt 骨架",
        "description": "judge1.0 Architect 幫手：讀取 設計.md 自動建立標準 task / must_do / terms / # job 骨架，讓 Architect 只需填 must_do 與 cases。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "單元資料夾：裡面有 設計.md 的那個資料夾"}},
            "required": ["folder"],
        },
        "function": run_scaffold_prompts,
    },
    {
        "name": "check-design",
        "參數": ["folder"],
        "一句": "第 2 站檢查點（Architect → Code Builder）：驗 設計.md、法、compare 門檻、標準 Prompt 與三語言 precheck",
        "description": "judge1.0 第 2 站放行門檻：驗標準格式、函式清單法、原話需求覆蓋、compare 在線內、Prompt 無塞行數作弊、Rust/Python/C 空殼預檢。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "單元資料夾：裡面有 設計.md、prompt_*.txt 和 cases_*.json"}},
            "required": ["folder"],
        },
        "function": run_check_design,
    },
    {
        "name": "precheck",
        "參數": ["folder"],
        "一句": "三語言空殼預檢（Rust / Python / C）：驗證資料夾裡所有 cases_*.json 的語法、參數與型別",
        "description": "judge1.0 三語言空殼預檢：Rust 走 rustc --emit=metadata、Python 走 ast 與參數檢查、C 走 gcc -fsyntax-only，確認所有假例子無誤。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "單元資料夾：裡面有 設計.md 和 cases_*.json"}},
            "required": ["folder"],
        },
        "function": run_precheck,
    },
    {
        "name": "architect",
        "參數": ["folder", "options"],
        "一句": "第 2 站 Architect（DeepSeek Direct）：產出 設計.md 與 cases_*.json，支援 --only fn1,fn2 局部替換不洗已過線函式",
        "description": "judge1.0 Architect 統一入口：呼叫 zhiyi.pipeline.architect_direct 產出設計與假例子並驗 check-design；傳 --only fn1,fn2 可機械鎖住其餘函式原字不動。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folder": {"type": "string", "description": "單元資料夾：裡面有 原話.md 與 模式.txt"},
                "options": {"type": "string", "description": "選填參數：如 --only fn1,fn2 或補充說明（可省略）"},
            },
            "required": ["folder"],
        },
        "function": run_architect,
    },
    {
        "name": "audit",
        "參數": ["folder", "options"],
        "一句": "KP2→KP3 跨文件審查（本機 Gemma 4 12B CPT，隨叫隨開 3060）：只讀對照 結構圖.md／原話.md／設計.md，抓漂移、邏輯漏洞與測資缺口（PASS/FLAG）",
        "description": "本機 Gemma 4 12B CPT 冷血只讀審查員：不改檔、不寫碼，比對 結構圖.md、原話.md 與 設計.md，寫入 審查報告.md 並回報 PASS 或 FLAG。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folder": {"type": "string", "description": "單元資料夾：要審查的 judge1.0 單元資料夾路徑"},
                "options": {"type": "string", "description": "選填參數：如 --only fn1,fn2 做增量審查"},
            },
            "required": ["folder"],
        },
        "function": run_audit,
    },
    {
        "name": "audit-product",
        "參數": ["repo"],
        "一句": "全產品跨單元契約、分類流向與 E2E 隔離／狀態轉換靜態稽核（零 LLM）",
        "description": "跨單元檢查 cases_*.json 與 AST 契約漂移、核心引擎分類流向死碼／單向 boundary、以及 E2E 測試隔離性與生命週期缺口。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "產品資料夾路徑（預設目前目錄）"},
            },
            "required": [],
        },
        "function": run_audit_product,
    },
    {
        "name": "skill",
        "參數": ["name"],
        "一句": "列出或印出內建的代理 skill 與結構圖範本（例：zhiyi skill structure-map；pip 安裝即可用，不用 clone repo）",
        "description": "列出內建 skill（architect、structure-map、zhiyi-gate）與結構圖範本，或印出其中一份的全文給代理讀。",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "選填：skill 名稱（如 structure-map）或範本（如 template/cli-tool）；留空列出全部"}},
            "required": [],
        },
        "function": run_skill,
    },
    {
        "name": "cost",
        "參數": ["folder"],
        "一句": "匯總單元或整個產品資料夾底下所有 usage.jsonl 的 token 用量與估算費用",
        "description": "從 usage.jsonl 實帳匯總 Architect / Auditor / Builder 的呼叫次數、輸入/輸出 token、耗時與估算美元費用。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "單元或產品資料夾（預設目前目錄）"}},
            "required": [],
        },
        "function": run_cost,
    },
    {
        "name": "build-unit",
        "參數": ["folder"],
        "一句": "單一軌道建置整支單元：先過 check-design 與鎖法 → 寫碼＋自修 → 簡單分數檢查與 compare 事後對帳",
        "description": "judge1.0 單一執行軌：強制先過 check-design 與函式清單法，整批只借還一次顯卡、逐函式寫碼自修最多 2 次，跑完對帳簡單分數與 compare 預估落差。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "單元資料夾：裡面有 設計.md、prompt_*.txt 和 cases_*.json"}},
            "required": ["folder"],
        },
        "function": run_build_unit,
    },
    {
        "name": "scout",
        "參數": ["query", "files"],
        "一句": "本機副手探勘（Gemma 4 12B，單卡 3060 隨叫隨開）：翻多檔／舊摘要／大 log，回傳逐字驗過的行號與原文證據卡",
        "description": "本機 Gemma 4 12B QAT 探勘副手：自動檢查 32K 預算與 3060 顯存、在 harness-zone 隨叫隨開並閒置自動歸還、逐字核對每一條行號與原文，省下雲端 Maintainer 上下文。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "查證問題：單一明確要找的證據或語意稽核條件"},
                "files": {"type": "string", "description": "目標檔案…：一個或多個檔案路徑（支援空白／逗號分隔與 glob）"},
            },
            "required": ["query", "files"],
        },
        "function": run_scout_tool,
    },
    {
        "name": "compress",
        "參數": ["folder"],
        "一句": "本機副手壓縮（Gemma 4 12B，單卡 3060 隨叫隨開）：掃描全產品 AST 與跨檔呼叫，產出 <=3KB 開工交接卡（現況卡.md）",
        "description": "本機 Gemma 4 12B QAT 狀態壓縮員：確定性 AST 抽取全產品符號與跨檔呼叫熱點，壓縮產出 <=3KB 現況卡.md 供下次新對話開工直接定位。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "產品資料夾：例 ~/products/my-app"}},
            "required": ["folder"],
        },
        "function": run_compress_tool,
    },
    {
        "name": "gate",
        "參數": ["mode", "target"],
        "一句": "系統級冷血初審（支援 [models.gate] 或本機 12B）：log 濾大失敗輸出；diff 審 git diff；map 進 KP1 前審 structure_map.md",
        "description": "系統級 Overall Auditor / Gatekeeper：mode=log 過濾測試失敗大 log；mode=diff 依紅線、結構圖與 [guard] 邊界審變更與新檔（PASS/FAIL/UNSURE）；mode=map 在進 KP1 前唯讀檢查 structure_map.md 整體合不合與有無重大問題（PASS/BLOCK，次要提醒不擋，不給改寫方案）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "description": "模式：log、diff 或 map"},
                "target": {"type": "string", "description": "目標：log 給測試指令，diff 給產品資料夾，map 給產品資料夾或 structure_map.md"},
            },
            "required": ["mode", "target"],
        },
        "function": run_gate_tool,
    },
    {
        "name": "status",
        "參數": ["repos"],
        "一句": "多產品標準 3 層狀態 JSON（Product → Units[] → Stages[6] ＋ Doctor ＋ Hardware），供 Board 與自動化使用",
        "description": "讀取產品 repo 與單元檔案，透過 harness_status 純核心產出標準 3 層狀態 JSON（不給參數時自動掃 ~/harness 與 ~/products/*）。",
        "inputSchema": {
            "type": "object",
            "properties": {"repos": {"type": "string", "description": "選填產品路徑…：留空自動掃 ~/harness 與 ~/products/*"}},
            "required": [],
        },
        "function": run_status_tool,
    },
    {
        "name": "board",
        "參數": ["options"],
        "一句": "啟動跨平台本機 Harness Board 網頁看板（預設 127.0.0.1:8765，加 --lan 開放手機區網／Tailscale）",
        "description": "啟動薄 HTTP 網頁伺服器提供即時 Harness Board 看板（讀取 /api/status 與安全唯讀設計檔）。",
        "inputSchema": {
            "type": "object",
            "properties": {"options": {"type": "string", "description": "選填參數：如 --lan --port 8765"}},
            "required": [],
        },
        "function": run_board_tool,
    },
    {
        "name": "doctor",
        "參數": ["options"],
        "一句": "環境一鍵健檢（Python / git / ruff / zhiyi.toml / data_dir / 模型槽 / product_guard），加 --json 輸出 JSON",
        "description": "檢查本機 Zhiyi / Harness 運作環境與設定是否齊全，任一必要項目缺漏回傳非零結束碼。",
        "inputSchema": {
            "type": "object",
            "properties": {"options": {"type": "string", "description": "選填參數：如 --json 或指定產品資料夾"}},
            "required": [],
        },
        "function": run_doctor_tool,
    },
    {
        "name": "init-product",
        "參數": ["folder"],
        "一句": "一鍵建立標準產品骨架（結構圖.md、產品驗收.json、py工作/、舊摘要/、AGENTS.md 與 product_guard hook）",
        "description": "冪等初始化一個 Zhiyi 產品資料夾並自動安裝 product_guard Git hook（不覆蓋已存在檔案）。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "產品資料夾：例 ~/products/my-app"}},
            "required": ["folder"],
        },
        "function": run_init_product_tool,
    },
    {
        "name": "init-unit",
        "參數": ["folder"],
        "一句": "一鍵建立標準單元骨架（原話.md、模式.txt、import.txt、外面/），開箱即過 KP1 check-prep",
        "description": "冪等初始化一個 py工作/<單元> 資料夾（不覆蓋已存在檔案）。",
        "inputSchema": {
            "type": "object",
            "properties": {"folder": {"type": "string", "description": "單元資料夾：例 ~/products/my-app/py工作/core_unit"}},
            "required": ["folder"],
        },
        "function": run_init_unit_tool,
    },
    {
        "name": "lang",
        "參數": ["lang"],
        "一句": "列出可選語言並切換介面語系（en / zh-TW），同步套用至 CLI 與 Board 看板",
        "description": "List available languages or switch default CLI & Board language (en / zh-TW) in zhiyi.toml.",
        "inputSchema": {
            "type": "object",
            "properties": {"lang": {"type": "string", "description": "語言代碼：留空列出清單，或填 en / zh-TW"}},
            "required": [],
        },
        "function": run_lang_tool,
    },
    {
        "name": "models",
        "參數": ["options"],
        "一句": "查看各角色（architect / auditor / builder / gate）用哪個模型，或一行切換預設：use claude-cli / openai / ollama …",
        "description": "Show which model each role uses, or switch with a preset: `use <preset> [--model M] [--url U] [--key-env VAR] [--slot a,b]`.",
        "inputSchema": {
            "type": "object",
            "properties": {"options": {"type": "string", "description": "選填：留空列出現況與預設 | use <預設> [--model M] [--url U] [--key-env VAR] [--slot a,b] [--timeout 秒]"}},
            "required": [],
        },
        "function": run_models_tool,
    },
    {
        "name": "rules",
        "參數": ["options"],
        "一句": "檢視或調整專案紀律層級（strict / guarded_limit / shell / sandbox），加 reset 一鍵回復原廠預設",
        "description": "Inspect, customize (`set <key> <val>`), or factory-reset (`reset`) [guard] discipline layers in zhiyi.toml.",
        "inputSchema": {
            "type": "object",
            "properties": {"options": {"type": "string", "description": "選填：[repo] | set <key> <val> [repo] | reset [repo] | --json"}},
            "required": [],
        },
        "function": run_rules_tool,
    },
    {
        "name": "scope",
        "參數": ["options"],
        "一句": "單次任務變更邊界鎖（既有大系統擴充模式）：set / check / show / clear，越界留 FLAG、commit 擋下並彈出通知",
        "description": "Manage per-worktree change-boundary lock (`set`, `check`, `show`, `clear`) for existing codebases.",
        "inputSchema": {
            "type": "object",
            "properties": {"options": {"type": "string", "description": "set --allow <globs> [--forbid <globs>] [repo] | check [repo] | show [repo] | clear [--reason ...] [repo] | --json"}},
            "required": [],
        },
        "function": run_scope_tool,
    },
]


def listed():
    """tools/list 的回話：每個工具的名字、說明、參數（不含做事的函式）。"""
    from zhiyi.config import get_lang
    from zhiyi.cli.mcp_en import english
    out = []
    for tool in TOOLS:
        if get_lang() == "en":
            out.append(english(tool))
        else:
            out.append({"name": tool["name"], "description": tool["description"], "inputSchema": tool["inputSchema"]})
    return {"tools": out}


def called(params):
    """tools/call 的回話：叫那個工具，交回它的字；出錯就把錯誤的字交回去（isError）。"""
    name = params.get("name")
    for tool in TOOLS:
        if tool["name"] == name:
            try:
                text = tool["function"](params.get("arguments") or {})
            except Exception as e:   # 工具出錯不讓 server 停，照實說
                return {"content": [{"type": "text", "text": "{}: {}".format(type(e).__name__, e)}], "isError": True}
            return {"content": [{"type": "text", "text": text}], "isError": False}
    names = []
    for tool in TOOLS:
        names.append(tool["name"])
    return {"content": [{"type": "text", "text": msg("There is no tool \"{}\". Available tools: {}", "沒有「{}」這個工具。有的工具：{}").format(
        name, msg(", ", "、").join(names))}], "isError": True}


def answer(message):
    """一個訊息的回話；通知（沒有 id）不用回，回 None。"""
    method = message.get("method")
    if "id" not in message:
        return None
    if method == "initialize":
        version = (message.get("params") or {}).get("protocolVersion", "2024-11-05")
        result = {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": {"name": "harness", "version": "0.1"}}
    elif method == "tools/list":
        result = listed()
    elif method == "tools/call":
        result = called(message.get("params") or {})
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "method not found: {}".format(method)}}
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if line == "":
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        reply = answer(message)
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
