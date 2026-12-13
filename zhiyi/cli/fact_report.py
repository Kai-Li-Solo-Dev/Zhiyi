"""事實報告：一場本機模型跑完，把 harness 自己已經印好、存好的事實，照固定的順序貼在同一頁（2026-11-22，Opus 寫，kai Y）

做什麼：給一場的名字（stages 底下的資料夾名，例 fo5q-fl-a-1），一段一段貼出來，每一段開頭寫它從哪裡來：
  1 自問句（問句落點.py 自己印的）、2 連做總表裡這一場的那一列、3 設定檔、4 寫_check.txt 整份（沒過的題都在裡面）、
  5 程式整份、6 簡單分數（簡單分數.py 自己印的）、7 照計畫了沒（plan_check.followed 交回的）、8 旗子。
原意：kai 11/22「those information is already being produced by elsewhere inside harness, and so what you need is just copy paste」。
  第一版每一格都自己重新組一句，275 行；「假例子 5 對 5 不對」被讀成「5 題全部不對」，總表原本寫的是 5/10。
不做什麼：不改寫、不重算、不挑欄位（來源有什麼就貼什麼）；不判斷原因；不印、不存任何一句推理；不改任何檔。
  來源不在就寫「沒有紀錄」。只有第 8 段旗子是這支自己算的（秒數超過 100），那一段有寫明。
誰用：Opus（shell 打 harness report <場名>，或 MCP 的 report 工具），報告照樣貼給 kai。
用法：python3 事實報告.py <場名>
"""
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

JUDGE = Path(__file__).resolve().parent.parent / "judge1" / "core"
from zhiyi.metrics import plan_check   # noqa: E402
from zhiyi import data_dir   # noqa: E402

from zhiyi.pipeline import function_list   # noqa: E402
from zhiyi.pipeline import exam   # noqa: E402   （11/29：引擎的報告照每一支的語言選量法）
from zhiyi.config import msg   # noqa: E402

SLOW = 100   # 超過這麼多秒就亮旗子（kai 11/19：一個 def 超過約 100 秒才把 prompt 拿給他）


def none():
    """「沒有紀錄」in the configured language: a source that is not there."""
    return msg("no record", "沒有紀錄")


def metric(key):
    """A simplicity score's name as shown (路數 / 巢狀 / 行數 stay the stored keys)."""
    from zhiyi.metrics.complexity import METRIC_EN
    return msg(METRIC_EN.get(key, key), key)


def joined(items):
    return msg(", ", "、").join(items)


def stages():
    return data_dir.where() / "stages"


def read_json(path):
    """讀一個 json 檔；檔不在回 None。"""
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def pairs(data):
    """一個 dict 照原本的順序印成「鍵：值｜鍵：值」，每一格都印，不挑、不改名。"""
    parts = []
    for key, value in data.items():
        parts.append("{}：{}".format(key, json.dumps(value, ensure_ascii=False)))
    return "｜".join(parts)


def printed_by(tool, arguments):
    """跑 judge 的一支工具（zhiyi 套件裡的模組，例 zhiyi.metrics.complexity），交回它自己印出來的字（原樣）。"""
    done = subprocess.run([sys.executable, "-m", tool] + arguments, capture_output=True, text=True)
    return (done.stdout + done.stderr).rstrip("\n")


def chain_row(run):
    """連做總表的檔、總表、這一場的那一列；找不到回 (None, None, None)。"""
    cut = run.rfind("-")
    if cut == -1:
        return None, None, None
    path = stages() / run[:cut] / "寫_chain.json"
    chain = read_json(path)
    if chain is None:
        return None, None, None
    for row in chain.get("def", []):
        if row.get("標籤") == run:
            return path, chain, row
    return None, None, None


def _has_resp(folder):
    return (folder / "寫_response.json").exists() or (folder / "dsh_events.jsonl").exists()


def question_part(run, folder):
    """第 1 段：問句落點.py 自己印的。它照名字的開頭找場次，開頭對到好幾場時只留這一場的那一行。"""
    lines = [msg("== 1 Self-questions (printed by metrics/question_trace.py; numbers only, no reasoning sentences) ==",
                 "== 1 自問句（實驗/問句落點.py 印的；只有數字，沒有推理的句子）==")]
    if not _has_resp(folder) or not (folder / "寫_prompt.txt").exists():
        return lines + [none()]
    same_start = 0
    for other in stages().iterdir():
        if other.name.startswith(run) and _has_resp(other):
            same_start += 1
    printed = printed_by("zhiyi.metrics.question_trace", [str(folder / "寫_prompt.txt"), run])
    if same_start == 1:
        return lines + [printed]
    kept = []
    for line in printed.splitlines():
        if line.startswith((run + "：", run + ": ")):
            kept.append(line)
    if not kept:
        return lines + [none() + msg(" (question_trace.py printed: ", "（問句落點.py 印的是：") + printed[:200] + msg(")", "）")]
    return lines + kept + [msg("({} runs share this name's start; the \"most-asked words\" table is their total, not pasted here)",
                               "（名字開頭一樣的有 {} 場，「被問最多的字」那張表是幾場合計，這裡不貼）").format(same_start)]


def chain_part(run):
    """第 2 段：連做總表裡這一場的那一列，加上總表的模型和上下文。"""
    path, chain, row = chain_row(run)
    if row is None:
        return [msg("== 2 This run's row in the chain table ==", "== 2 連做總表裡這一場的那一列 =="),
                none() + msg(" (this run is not part of a chain, or the table does not list it)", "（這一場不是連做，或總表裡沒有它）")], None
    lines = [msg("== 2 This run's row in the chain table ({}) ==", "== 2 連做總表裡這一場的那一列（{}）==").format(path)]
    lines.append(msg("model: {} | context: {}", "模型：{}｜上下文：{}").format(json.dumps(chain.get("模型"), ensure_ascii=False), chain.get("上下文")))
    lines.append(pairs(row))
    return lines, row


def setting_part(folder):
    """第 3 段：這一場送出去的設定。"""
    path = folder / "寫_設定.json"
    setting = read_json(path)
    if setting is None:
        return [msg("== 3 Settings ==", "== 3 設定 =="), none()]
    return [msg("== 3 Settings ({}) ==", "== 3 設定（{}）==").format(path), pairs(setting)]


def check_part(folder):
    """第 4 段：系統檢查的結果，寫_check.txt 整份原樣（沒過的題一題一行，都在裡面）。"""
    path = folder / "寫_check.txt"
    if not path.exists():
        return [msg("== 4 System check ==", "== 4 系統檢查 =="), none()]
    head = msg("== 4 System check ({}, whole file; each line starting with \"  - \" is a failed example case or a broken rule: "
               "case | expected | actual | wrong) ==",
               "== 4 系統檢查（{}，整份；「  - 」開頭的每一行是一題沒過的假例子或一條不符合的規則：題名｜預期｜實際｜不對）==").format(path)
    return [head, path.read_text(encoding="utf-8").rstrip("\n")]


def code_part(folder):
    """第 5 段：交出來的程式整份。回 (要印的行, 程式的字或 None)。"""
    path = folder / "寫_code.py"
    if not path.exists():
        return [msg("== 5 Code ==", "== 5 程式 =="), none()], None
    code = path.read_text(encoding="utf-8")
    if code.strip() == "":
        return [msg("== 5 Code ({}) ==", "== 5 程式（{}）==").format(path), msg("Nothing handed in (the file is empty)", "沒交出（這個檔是空的）")], None
    return [msg("== 5 Code ({}, whole file) ==", "== 5 程式（{}，整份）==").format(path), code.rstrip("\n")], code


def exceptions_of(part_folder):
    """kai 看過、說可以超過的函式：{函式: 那一行寫的原因}。記在那一支或上一層（引擎）的 例外.txt，一行一個「函式：原因」。
    （kai 11/25：read_value 是 Rust 把一張表寫成一格一行的樣子，分段寫、段跟段之間空一行就管得住。）"""
    found = {}
    for path in (Path(part_folder).parent / "例外.txt", Path(part_folder) / "例外.txt"):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if "：" in line and not line.startswith("#"):
                name, reason = line.split("：", 1)
                found[name.strip()] = reason.strip()
    return found


def score_part(folder, code):
    """第 6 段：簡單分數.py 自己印的。"""
    lines = [msg("== 6 Simplicity scores (printed by metrics/complexity.py; one row per def, then the scores over the comfortable range) ==",
                 "== 6 簡單分數（實驗/簡單分數.py 印的；一列一個 def，後面是超過舒服範圍的格）==")]
    if code is None:
        return lines + [none()]
    arguments = [str(folder / "寫_code.py")]
    language = (read_json(folder / "寫_設定.json") or {}).get("語言")
    if language == "rust":   # judge1.0 的 Rust 場（11/25）：換 Rust 的量法，只印數字
        arguments.append("--rust")
    if language == "c":   # judge1.0 的 C 場（11/29）：C 的量法，照 Rust 那一組標準
        arguments.append("--c")
    if language == "typescript":
        arguments.append("--ts")
    if language == "go":
        arguments.append("--go")
    return lines + [printed_by("zhiyi.metrics.complexity", arguments)]


def plan_part(folder, code, name):
    """第 7 段：照計畫了沒。這個結果沒有存檔，拿交出來的程式叫 plan_check.followed 再算一次，交回什麼就貼什麼。"""
    lines = [msg("== 7 Did it follow the plan (metrics/plan_check.py followed, computed now on the code in part 5) ==",
                 "== 7 照計畫了沒（實驗/plan_check.py 的 followed，拿第 5 段的程式當場算）==")]
    check = read_json(folder / "寫_check.json")
    plans = []
    if check is not None:
        plans = (check.get("推過去") or {}).get("計畫") or []
    if code is None or not plans:
        return lines + [none() + msg(" (no code, or no plan was pushed in this run)", "（沒有程式，或這一場沒有推計畫）")]
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return lines + [msg("The code does not parse (SyntaxError); cannot compute", "程式讀不懂（SyntaxError），算不了")]
    text = code
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            text = ast.unparse(node)
    catalog = plan_check.load_catalog(str(Path(plan_check.__file__).resolve().parent / "method_library" / "計畫目錄.json"))
    got = plan_check.followed(text, plans, catalog)
    return lines + [msg("plans pushed to it: {} | {}", "推給它的計畫：{}｜{}").format(json.dumps(plans, ensure_ascii=False), pairs(got))]


def flag_part(row, folder):
    """第 8 段：旗子。只有這一段是這支自己算的：第 2 段的「秒」超過 100。輪數多不多沒有定數字，不判。"""
    lines = [msg("== 8 Flags (computed here: the seconds in part 2 over {}) ==", "== 8 旗子（這支自己算的：第 2 段的秒超過 {}）==").format(SLOW)]
    if row is None or row.get("秒") is None:
        return lines + [none()]
    if row["秒"] > SLOW:
        return lines + [msg("Over {} seconds ({} seconds). The prompt is at {}", "超過 {} 秒（{} 秒）。prompt 在 {}").format(SLOW, row["秒"], folder / "寫_prompt.txt")]
    return lines + [msg("none", "無")]


def stuck_part(folder):
    """本機 AI 交的報告（stage_run 的 report 出口，11/23）：有 寫_回報.json 才有這一段——它說的兩格，和它實際叫過的工具，並排。"""
    told = read_json(folder / "寫_回報.json")
    if told is None:
        return []
    lines = [msg("== 9 The local AI's report ({}; it handed in this instead of code) ==",
                 "== 9 本機 AI 交的報告（{}；它沒交程式，交了這份）==").format(folder / "寫_回報.json")]
    lines.append(msg("where it says it went: {}", "它說去過哪裡：{}").format(told.get("它說去過哪裡")))
    lines.append(msg("the problem it reports: {}", "它說的問題：{}").format(told.get("它說的問題")))
    if told.get("原樣"):
        lines.append(msg("(the report did not split into the two fields; as written: {})", "（報告讀不成兩格，原樣：{}）").format(told["原樣"]))
    lines.append(msg("tools it actually called (in order):", "它實際叫過的工具（照順序）："))
    for call in told.get("它實際叫過的工具", []):
        lines.append("  {} {}".format(call["工具"], call["參數"]))
    return lines


def report(run):
    """一場的報告（一串字）。這一場不在就丟 ValueError，訊息裡列最近的幾場。"""
    folder = stages() / run
    if not folder.is_dir():
        recent = sorted(stages().iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
        names = []
        for p in recent[:8]:
            names.append(p.name)
        raise ValueError(msg("There is no run \"{}\" under stages. Most recent runs: {}",
                             "stages 底下沒有「{}」這一場。最近的幾場：{}").format(run, joined(names)))
    chain_lines, row = chain_part(run)
    code_lines, code = code_part(folder)
    name = row.get("def") if row else None
    lines = [msg("Facts of run {} ({})", "場 {} 的事實（{}）").format(run, folder)]
    lines.extend(question_part(run, folder))
    lines.extend(chain_lines)
    lines.extend(setting_part(folder))
    lines.extend(check_part(folder))
    lines.extend(code_lines)
    lines.extend(score_part(folder, code))
    lines.extend(plan_part(folder, code, name))
    lines.extend(flag_part(row, folder))
    lines.extend(stuck_part(folder))
    return "\n".join(lines)


def sent_runs(folder):
    """一支 py 的資料夾裡 場.jsonl 記的每一場（送.sh 每送一次記一行），照函式分：{函式: [場名, …]}，函式照第一次送的順序。"""
    by_name = {}
    path = folder / "場.jsonl"
    if not path.exists():
        return by_name
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() == "":
            continue
        row = json.loads(line)
        if row["函式"] not in by_name:
            by_name[row["函式"]] = []
        by_name[row["函式"]].append(row["場"])
    return by_name


def scope_line(folder):
    """一支的 原話.md 裡「範圍」那一段的第一行字；沒有回空的字。"""
    path = folder / "spec.md"
    if not path.exists():
        path = folder / "原話.md"
    if not path.exists():
        return ""
    lines = path.read_text(encoding="utf-8").splitlines()
    for k, line in enumerate(lines):
        if line.startswith("#") and any(k in line.lower() for k in ("範圍", "scope")):
            for after in lines[k + 1:]:
                if after.strip() != "":
                    return after.strip()
    return ""


def engine_report(folder):
    """一個引擎的報告（kai 11/25：報告是為了出了 bug 好回來找）：有哪幾支｜每個函式一行（拿到交出、誰叫誰、多大）｜回來會比較難的｜怎麼回來。
    都是從檔裡讀的事實：每一支的 場.jsonl、每個函式最後一場的程式、簡單分數.py 量的那幾格、對照/ 裡有什麼。誰叫誰是在程式裡找函式的名字。"""
    from zhiyi.pipeline import passed_functions
    from zhiyi.metrics import complexity
    parts = sorted((passed_functions.first_time(d), d) for d in folder.iterdir() if d.is_dir() and passed_functions.first_time(d) is not None)
    rows = []   # 每個函式：支、名字、程式、場、送了幾次、全過沒
    for _, part in parts:
        for name, runs in sent_runs(part).items():
            code_path = stages() / runs[-1] / "寫_code.py"
            code = code_path.read_text(encoding="utf-8") if code_path.exists() else ""
            rows.append({"支": part.name, "函式": name, "程式": code, "場": runs[-1], "送": len(runs), "過": passed_functions.passed(runs[-1])})
    names = [row["函式"] for row in rows]
    for row in rows:
        row["叫"] = [n for n in names if n != row["函式"] and passed_functions.calls(row["程式"], n)]
    for row in rows:
        row["被叫"] = [other["函式"] for other in rows if row["函式"] in other["叫"]]
        measured = (complexity.measure_c if exam.language_of(folder / row["支"]) == "c" else complexity.measure_rust)(row["程式"], row["函式"])
        row["量"] = measured[0] if measured else {"路數": 0, "巢狀": 0, "行數": 0}
    lines = [msg("Engine report ({})", "引擎的報告（{}）").format(folder)]
    lines.append(msg("== 1. Parts (in the order they were started; one part's full report: harness py <that part's folder>) ==",
                     "== 一、有哪幾支（照開始做的先後；一支的整份報告：harness py <那一支的資料夾>）=="))
    for number, (_, part) in enumerate(parts, 1):
        count = sum(1 for row in rows if row["支"] == part.name)
        lines.append(msg("{}. {} | {} functions | {}", "{}. {}｜{} 個函式｜{}").format(number, part.name, count, scope_line(part)[:150]))
    lines.append("")
    lines.append(msg("== 2. Each function ({} in all): takes and returns | calls | called by | paths, nesting, lines | times sent ==",
                     "== 二、每個函式（共 {} 個）：拿到和交出｜它叫誰｜誰叫它｜路數、巢狀、行數｜送了幾次 ==").format(len(rows)))
    for row in rows:
        lines.append("[{}] {}".format(row["支"], passed_functions.signature(row["程式"], row["函式"])))
        lines.append(msg("    calls: {} | called by: {} | paths {}, nesting {}, lines {} | sent {} times, last run {} ({})",
                         "    它叫：{}｜叫它的：{}｜路數 {}、巢狀 {}、行數 {}｜送了 {} 次，最後一場{}（{}）").format(
            joined(row["叫"]) or msg("none", "沒有"), joined(row["被叫"]) or msg("none (the top one, or nothing uses it yet)", "沒有（最上面的，或還沒有人用）"),
            row["量"]["路數"], row["量"]["巢狀"], row["量"]["行數"], row["送"],
            msg("all passed", "全過") if row["過"] else msg("not passed", "沒過"), row["場"]))
    lines.append("")
    over, excused = [], []
    for row in rows:
        beyond = ["{} {} > {}".format(metric(key), row["量"][key], line) for key, line in complexity.COMFORT_RUST.items() if row["量"][key] > line]
        allowed = exceptions_of(folder / row["支"])
        if beyond and row["函式"] in allowed:
            excused.append(msg("{} ({}): {} | {}", "{}（{}）：{}｜{}").format(row["函式"], row["支"], joined(beyond), allowed[row["函式"]]))
        elif beyond:
            over.append(msg("{} ({}): {}", "{}（{}）：{}").format(row["函式"], row["支"], joined(beyond)))
    lines.append(msg("== 3. Over the limits (the Rust standard: {}) ==", "== 三、沒過報告的（超過 Rust 的標準：{}）==").format(
        joined("{} {}".format(metric(k), v) for k, v in complexity.COMFORT_RUST.items())))
    lines.extend(over or [msg("none", "沒有")])
    if excused:
        lines.append(msg("Over, but the Human Owner reviewed and allowed them (例外.txt):", "超過但 Human Owner 看過、算例外的（例外.txt）："))
        lines.extend("  " + line for line in excused)
    lines.append("")
    lines.append(msg("== 3b. The three largest of each score (measured facts) ==", "== 三之二、每一格最大的三個（量出來的事實）=="))
    for key in ("巢狀", "路數", "行數"):
        top = sorted(rows, key=lambda row: -row["量"][key])[:3]
        lines.append(msg("{}: {}", "{}：{}").format(metric(key), joined(msg("{} {} ({})", "{} {}（{}）").format(row["函式"], row["量"][key], row["支"]) for row in top)))
    lines.append("")
    lines.append(msg("== 4. How to come back when there is a bug ==", "== 四、出了 bug 怎麼回來 =="))
    lines.append(msg("- Where a function's code is: the run is in the brackets at the end of its line above; the code is {}/<run>/寫_code.py; "
                     "its design is in <part>/設計.md, its prompt and example cases are <part>/prompt_<function>.txt, cases_<function>.json",
                     "- 一個函式的程式在哪：上面那一行最後括號裡是它的場，程式是 {}/<場>/寫_code.py；它的設計在 <支>/設計.md，prompt 和假例子是 <支>/prompt_<函式>.txt、cases_<函式>.json").format(stages()))
    lines.append(msg("- Re-test one function (not sent, not recorded): cd <part> && harness try <code file> prompt_<function>.txt cases_<function>.json",
                     "- 一個函式重考（不送、不記）：cd <支> && harness try <程式檔> prompt_<函式>.txt cases_<函式>.json"))
    lines.append(msg("- Redesign one function: cd <part>, open a clean worker and type /judge1:design-py report <what you saw>",
                     "- 重新設計一個函式：cd <支>，開一個乾淨的工人打 /judge1:design-py 報告 <看到什麼>"))
    lines.append(msg("- Join the whole engine into one file and compile it: harness build {} \"<the part that starts the run>\"",
                     "- 整個引擎接成一個檔、編成執行檔：harness build {} \"<開始跑的那一段>\"").format(folder))
    checks = folder / "對照"
    if checks.is_dir():
        lines.append(msg("- Checks against the real thing ({}):", "- 對真的東西（{}）：").format(checks))
        for path in sorted(checks.iterdir()):
            first = ""
            if path.suffix in (".py", ".sh", ".rs"):
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip().startswith(("#", "//")) and not line.startswith("#!"):
                        first = line.strip().lstrip("#/ ").strip()
                        break
            lines.append("    {}{}".format(path.name, msg(": ", "：") + first if first else ""))
    else:
        lines.append(msg("- Checks against the real thing: ", "- 對真的東西：") + none() + msg(" (this engine has no 對照/ folder)", "（這個引擎沒有 對照/ 資料夾）"))
    return "\n".join(lines)


def _unit_max_functions():
    """Return the configured per-unit function cap (default 20; <= 0 disables)."""
    from zhiyi.pipeline import kp_precheck
    fn = getattr(kp_precheck, "max_functions_per_unit", None)
    if callable(fn):
        return fn()
    env_val = os.environ.get("ZHIYI_MAX_FUNCTIONS_PER_UNIT")
    if env_val is not None and env_val.strip() != "":
        try:
            return int(env_val.strip())
        except ValueError:
            pass
    try:
        from zhiyi import config as zhiyi_config
        val = (zhiyi_config.load_config().get("zhiyi") or {}).get("max_functions_per_unit")
        if val is not None:
            return int(val)
    except Exception:
        pass
    return 20


def _unit_size_line(listed, by_name):
    """Format the unit-level Simple Core function-count ceiling line for py_report."""
    count = len(listed["函式"]) if listed is not None else len(by_name)
    cap = _unit_max_functions()
    if cap <= 0:
        return msg(f"Unit size: {count} functions (cap disabled)", f"函式清單上限：{count} 個（上限已停用）")
    if count > cap:
        return msg(
            f"⚠ Unit size: {count}/{cap} functions (OVER LIMIT; sweet spot 5-15)",
            f"⚠ 函式清單超線：{count}/{cap} 個（建議 5–15 個，請拆單元或移除無意義 wrapper）",
        )
    return msg(
        f"Unit size: {count}/{cap} functions (PASS; sweet spot 5-15)",
        f"函式清單上限：{count}/{cap} 個（PASS，建議 5–15 個）",
    )


def py_report(folder_text):
    """一支 py 的報告（judge1.0 那一頁的第 6 步，kai 11/23 Y）：kai 的原話和要求｜每個函式的結果和本機 AI 寫的程式｜整支。
    都是貼的：原話.md 整份、每個函式最後送的那一場在 report 裡的那幾行。只有「送了幾次」是這支自己數的。"""
    folder = Path(folder_text).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError(msg("No such folder: {}", "沒有這個資料夾：{}").format(folder))
    if (folder / "型別.rs").exists() and not (folder / "場.jsonl").exists() and any((d / "場.jsonl").exists() for d in folder.iterdir() if d.is_dir()):
        return engine_report(folder)   # 這個資料夾是一個引擎（共用的 型別.rs，裡面每一支一個子資料夾）
    lines = [msg("py report ({})", "py 的報告（{}）").format(folder)]
    words = folder / "spec.md"
    if not words.exists():
        words = folder / "原話.md"
    lines.append(msg("== 1. The owner's words and requirements ({}, whole file) ==", "== 一、原話和要求（{}，整份）==").format(words))
    if words.exists():
        lines.append(words.read_text(encoding="utf-8").rstrip("\n"))
    else:
        lines.append(none() + msg(" (this folder has no spec.md / 原話.md)", "（這個資料夾沒有 原話.md）"))
    by_name = sent_runs(folder)
    from zhiyi.pipeline import keypoints
    drift = keypoints.check_post_drift(folder) if by_name else {"lines": [], "over_limit": [], "drift_warnings": []}
    if drift["lines"] or drift["over_limit"]:
        lines.append(msg("== 0. Keypoint checks and compare drift ==", "== 零、關鍵檢查點與 compare 事後對帳 =="))
        lines.extend(drift["lines"])
        if drift["over_limit"]:
            lines.append(keypoints.diagnose_failure(folder, [], drift))
    lines.append(msg("== 2. Each function (sent to the local AI; {}) ==", "== 二、每個函式（送過本機 AI 的；{}）==").format(folder / "場.jsonl"))
    listed = function_list.record_of(folder)   # tools/judge1/函式清單.py 第一次送的時候記的（記在外面的 紀錄/judge1函式清單/）
    if listed is None:
        lines.append(msg("函式清單 (function list): ", "函式清單：") + none())
    else:
        not_sent = []
        for name in listed["函式"]:
            if name not in by_name:
                not_sent.append(name)
        lines.append(msg("函式清單 (function list, recorded {}, {} functions): {} | not sent yet: {}",
                         "函式清單（{} 記的，{} 個）：{}｜還沒送：{}").format(
            listed["時間"], len(listed["函式"]), joined(listed["函式"]), joined(not_sent) or msg("none", "沒有")))
    lines.append(_unit_size_line(listed, by_name))
    if not by_name:
        lines.append(none() + msg(" (no function has been sent yet)", "（還沒有函式送過）"))
    whole = []
    for name, runs in by_name.items():
        run = runs[-1]
        run_folder = stages() / run
        lines.append("")
        lines.append(msg("-- {}: sent {} times, the last one below ({}) --", "-- {}：送了 {} 次，下面是最後一次（{}）--").format(name, len(runs), run))
        chain_lines, row = chain_part(run)
        if row is None:
            lines.append(none() + msg(" (the chain table does not list this run)", "（總表裡沒有這一場）"))
        else:
            lines.append(pairs(row))
        for part in question_part(run, run_folder)[1:]:
            for line in part.splitlines():   # 只留這一場的那一行（自問幾句），合計和「被問最多的字」不貼
                if line.startswith((run + "：", run + ": ")) or line.startswith(none()):
                    lines.append(line)
        code_lines, code = code_part(run_folder)
        lines.extend(code_lines[1:])
        lines.extend(stuck_part(run_folder))
        if code is not None:
            score = score_part(run_folder, code)[1]
            if name in exceptions_of(folder) and ("超過" in score or "| over:" in score):
                score += msg(" | exception (the Human Owner reviewed it; this overage does not count as a fail): ",
                             " ｜例外（Human Owner 看過，這個超過不算沒過）：") + exceptions_of(folder)[name]
            lines.append(score)
            whole.append(code.rstrip("\n"))
    lines.append("")
    lines.append(msg("== 3. The whole file (each function's last code above, joined in the order first sent) ==",
                     "== 三、整支（上面每個函式最後一次的程式，照第一次送的順序接起來）=="))
    if whole:
        lines.append("\n\n\n".join(whole))
    else:
        lines.append(none())
    return "\n".join(lines)


def main():
    if len(sys.argv) != 2:
        sys.exit(msg("usage: python3 -m zhiyi.cli.fact_report <run name>", "用法：python3 事實報告.py <場名>"))
    try:
        print(report(sys.argv[1]))
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
