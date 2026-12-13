"""已有的函式：要送一個函式時，把這支 py 其他已經寫好、過了的函式準備好，讓本機 AI 寫的函式叫得到它們。（kai 11/23 Y：由系統接，當成標準）

做什麼：給一支 py 的資料夾、要送的函式、它的 prompt 檔。看 場.jsonl 記的其他函式最後一場：
  過了的（總表寫「全過」）、而且 agent 的 prompt 裡有提到名字的，拿它的程式和送出去的那份 prompt。一個都沒有就什麼都不做，印空的。
  有的話在資料夾的 送出的/ 底下寫兩個檔，印它們的路徑（一行一個）：
    前面_<函式>.py   ：那幾個函式的程式接起來——系統拿例子跑的時候放在前面（舊環境的 --前面）。
    prompt_<函式>.txt：agent 寫的 prompt，加一段「not in your file」——每個已有的函式一筆：名字和參數（從程式讀）、
                        拿到、交出、例子（從那個函式自己送出去的 prompt 的 task 原樣抄）。
原意：跑的時候有什麼、prompt 上說有什麼，從同一個來源產生，不會對不上
  （11/23 rl9：prompt 說系統會給、環境沒給，本機 AI 挖了六輪；「怎麼進來的」「是不是我定義的」被問了一百多次）。
不做什麼：不改 agent 寫的 prompt 檔和假例子檔；沒過的函式不給；agent 的 prompt 裡沒提到名字的函式不給（用不到的不塞給本機 AI）。
誰用：送.sh。
用法：python3 -m zhiyi.pipeline.passed_functions <py 的資料夾> <要送的函式> <prompt 檔>
"""
import ast
import json
import re
import sys
from pathlib import Path

from zhiyi import data_dir   # noqa: E402
from zhiyi.config import msg   # noqa: E402

HEAD = "# not in your file; the system gives these when your code runs (do not write them; use them by these names):"
JOB_LINE = "# job:"


def last_runs(folder, sending):
    """場.jsonl 裡其他函式（不含要送的那個）最後送的那一場：{函式: 場名}，照第一次送的順序。"""
    found = {}
    path = Path(folder) / "場.jsonl"
    if not path.exists():
        return found
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() == "":
            continue
        row = json.loads(line)
        if row["函式"] != sending:
            found[row["函式"]] = row["場"]
    return found


def passed(run):
    """這一場在連做總表裡是不是「全過」。"""
    board = data_dir.where() / "stages" / run.rsplit("-", 1)[0] / "寫_chain.json"
    if not board.exists():
        return False
    for row in json.loads(board.read_text(encoding="utf-8"))["def"]:
        if row.get("標籤") == run:
            return row.get("狀態") == "全過"
    return False


def task_of(prompt):
    """一份 prompt 最上面的 task = {...}，讀成 dict；讀不出來回空的 dict。"""
    if not prompt.startswith("task = {"):
        return {}
    try:
        return ast.literal_eval(prompt[len("task = "):prompt.index("\n}") + 2])
    except (ValueError, SyntaxError):
        return {}


def signature(code, name):
    """程式裡那個函式的名字和參數，例 pick_state(labels, keys)；找不到就只有名字。
    Rust 的程式：fn 那一行到 { 以前原樣（參數和交出的型別都在上面），例 fn read_value(f: &mut dyn Read, kind: u32) -> Result<Value, String>。"""
    rust = re.search(r"\bfn\s+{}\b[^{{]*".format(re.escape(name)), code)
    if rust is not None:
        return " ".join(rust.group(0).split())
    ts = re.search(r"(?:export\s+)?(?:async\s+)?function\s+{}\b[^{{]*".format(re.escape(name)), code)
    if ts is not None:
        return " ".join(ts.group(0).split())
    go = re.search(r"\bfunc\s+(?:\([^)]*\)\s*)?{}\b[^{{]*".format(re.escape(name)), code)
    if go is not None:
        return " ".join(go.group(0).split())
    c = re.search(r"(?m)^[ \t]*((?:static\s+|inline\s+)*[A-Za-z_][\w \t\*]*?\b{}\s*\([^;{{}}]*\))\s*\{{".format(re.escape(name)), code)
    if c is not None:   # C 的程式（11/29）：開頭那一行到 { 以前原樣，例 float dot_q8_avx2(const uint8_t *row, const int8_t *x, int groups)
        return " ".join(c.group(1).split())
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return name
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return "{}({})".format(name, ", ".join(a.arg for a in node.args.args))
    return name


def section(ready):
    """「not in your file」那一段的字。ready：[(函式, 程式, 它送出去的 prompt), …]"""
    lines = [HEAD]
    for name, code, prompt in ready:
        task = task_of(prompt)
        lines.append("#   {}: gets {}; returns {}".format(signature(code, name), task.get("gets", "?"), task.get("returns", "?")))
        if task.get("example"):
            lines.append("#     e.g. {}".format(task["example"]))
    return "\n".join(lines)


def with_section(prompt, text):
    """把那一段放進 prompt：有「# job:」那一行就放在它前面，沒有就接在最後。"""
    at = prompt.rfind("\n" + JOB_LINE)
    if at == -1:
        return prompt.rstrip("\n") + "\n\n" + text + "\n"
    return prompt[:at].rstrip("\n") + "\n\n" + text + "\n" + prompt[at:]


def ready_functions(folder, sending, prompt_path):
    """這支 py 其他已經寫好、過了、而且 prompt 有提到名字的函式：[(名字, 程式, 它送出去的 prompt)]，照第一次送的順序。只讀，不寫檔。
    沒過的函式印一行說沒給。送.sh（經過 prepare）和 harness try 都從這裡拿，放在前面的是同一批。"""
    folder = Path(folder)
    stages = data_dir.where() / "stages"
    ready = []
    asked = Path(prompt_path).read_text(encoding="utf-8")
    for name, run in last_runs(folder, sending).items():
        if not re.search(r"\b{}\b".format(re.escape(name)), asked):   # agent 的 prompt 沒提到這個函式的名字：這個函式用不到它，不給
            continue
        code_path = stages / run / "寫_code.py"
        if not passed(run) or not code_path.exists():
            print(msg("{}: its last run ({}) did not pass everything; not included.", "{} 最後一場（{}）沒有全過，不給。").format(name, run), file=sys.stderr)
            continue
        ready.append((name, code_path.read_text(encoding="utf-8").strip(), (stages / run / "寫_prompt.txt").read_text(encoding="utf-8")))
    return ready


def first_time(folder):
    """一支的 場.jsonl 第一行的時間（這一支第一次送是什麼時候）；還沒送過回 None。
    重做過的一支（舊的 場.jsonl 搬走了）在資料夾放 開始時間.txt，寫它重做以前第一次送的時間：它在引擎裡的先後不因為重做變
    （11/30：forward 重做以後第一次送變成比 generate 晚，generate 看不到 forward_batch）。"""
    kept = Path(folder) / "開始時間.txt"
    if kept.exists() and (Path(folder) / "場.jsonl").exists():
        return kept.read_text(encoding="utf-8").split("\n")[0].strip()
    path = Path(folder) / "場.jsonl"
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() != "":
            return json.loads(line).get("時間", "")
    return None


def _unit_order_from_structure_map(folder):
    """若本層、上一層或 模式.txt 指過去有標準 結構圖.md，依第 4 段拆成的單元順序回傳 [單元名, ...]；沒有或讀不到回 []。"""
    from zhiyi.pipeline import keypoints
    smap = keypoints.find_structure_map(folder)
    if smap is None or not smap.is_file():
        return []
    parsed = keypoints.parse_structure_map(smap.read_text(encoding="utf-8"))
    return [u["name"] for u in parsed["units"]]


def earlier_parts(folder):
    """這一支屬於一個專案／引擎時，同一個專案裡排在它前面的每一支的資料夾。
    優先照 結構圖.md 第 4 段顯式單元順序（重做任何一支都不會亂序，免放 開始時間.txt）；沒有 結構圖.md 的舊引擎退回照 first_time 排。"""
    folder = Path(folder).resolve()
    order = _unit_order_from_structure_map(folder)
    if folder.name in order:
        idx = order.index(folder.name)
        out = []
        for uname in order[:idx]:
            cand = folder.parent / uname
            if cand.is_dir() and first_time(cand) is not None:
                out.append(cand)
        return out
    if not (folder.parent / "型別.rs").exists():
        return []
    mine = first_time(folder)
    found = []
    for other in folder.parent.iterdir():
        if not other.is_dir() or other == folder:
            continue
        theirs = first_time(other)
        if theirs is None:
            continue
        if mine is None or theirs < mine:
            found.append((theirs, other))
    return [other for _, other in sorted(found)]


def engine_c_parts(folder):
    """同一個引擎裡每一支 C 的（模式.txt 寫「語言：c」、送過的），不管比這一支早還是晚開始，照開始的先後（11/29）。
    C 的支不叫 Rust，所以每一支 Rust 都看得到它們（cpu_c 比 matvec 晚開始，matvec 卻要叫它）。"""
    folder = Path(folder).resolve()
    if not (folder.parent / "型別.rs").exists():
        return []
    from zhiyi.pipeline import exam
    found = []
    for other in folder.parent.iterdir():
        if not other.is_dir() or other == folder or exam.language_of(other) != "c":
            continue
        theirs = first_time(other)
        if theirs is not None:
            found.append((theirs, other))
    return [other for _, other in sorted(found)]


def part_functions(folder):
    """一支裡每個函式最後一場全過的：[(名字, 程式, 它送出去的 prompt)]，照第一次送的順序。"""
    stages = data_dir.where() / "stages"
    rows = []
    for name, run in last_runs(folder, None).items():
        code_path = stages / run / "寫_code.py"
        if passed(run) and code_path.exists():
            rows.append((name, code_path.read_text(encoding="utf-8").strip(), (stages / run / "寫_prompt.txt").read_text(encoding="utf-8")))
    return rows


def everything_in_front(folder, sending, prompt_path):
    """考一個函式時放在前面的全部：回 (放在前面的那一段字, 要寫進「not in your file」那一段的函式)。
    同一支的：照 ready_functions（過了、prompt 有提到名字的）。
    引擎裡前面幾支的：prompt 有提到那一支的任何一個函式，就把那一支整支放在前面（它的函式互相叫，少一個 Rust 就編不過）；
    已經放進來的程式叫到哪一支的函式，那一支也整支放進來，一直加到沒有新的
    （11/26 attn_core：prompt 只提 round_to_f16，放進了 matvec，matvec 要叫的 unpack_weights 卻沒進來，整個檔編不過）。
    寫進那一段的只有提到名字的那幾個。"""
    asked = Path(prompt_path).read_text(encoding="utf-8")
    ready = ready_functions(folder, sending, prompt_path)
    in_front = ready
    from zhiyi.pipeline import exam
    mine = exam.language_of(folder)
    in_front = whole_and_no_callers(part_functions(folder), [name for name, _, _ in ready], sending)
    included_code = [code for _, code, _ in in_front]
    taken, shown = {}, []
    if mine == "rust":   # 11/29：C 的支（不管早晚）不貼進 Rust 檔，考的時候另外編好連進來（考.c_libraries）；prompt 提到它的函式就寫進「not in your file」那一段
        for other in engine_c_parts(folder):
            shown = [row for row in part_functions(other) if calls(asked, row[0])] + shown
    for other in reversed(earlier_parts(folder)):   # 後面的支會叫前面的支，所以從最晚的往前找
        if (exam.language_of(other) == "c") != (mine == "c"):   # 考 Rust 時 C 的支上面處理過了；考 C 時只放 C 的支
            continue
        rows = part_functions(other)
        const_names = []
        if mine == "python" and (other / "import.txt").is_file():
            try:
                for node in ast.parse((other / "import.txt").read_text(encoding="utf-8")).body:
                    if isinstance(node, ast.Assign):
                        const_names.extend(t.id for t in node.targets if isinstance(t, ast.Name))
            except SyntaxError:
                pass
        named = [row for row in rows if calls(asked, row[0])]
        const_ref = any(calls(asked, cn) or any(calls(code, cn) for code in included_code) for cn in const_names)
        mod_ref = (mine == "python") and (calls(asked, other.name) or any(calls(code, other.name) for code in included_code))
        needed = any(calls(code, row[0]) for code in included_code for row in rows)
        if named or const_ref or mod_ref or needed:
            taken[other] = (rows, const_names)
            included_code.extend(code for _, code, _ in rows)
            shown = (rows if (mod_ref or const_ref) and not named else named) + shown
    pieces = []
    for other in earlier_parts(folder):   # 放的順序照開始的先後
        if other in taken:
            rows_o, consts_o = taken[other]
            if mine == "python" and (other / "import.txt").is_file():
                imp = (other / "import.txt").read_text(encoding="utf-8").strip()
                if imp:
                    pieces.append(imp)
            pieces.extend(code for _, code, _ in rows_o)
            if mine == "python" and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", other.name):
                all_syms = list(dict.fromkeys([fn_n for fn_n, _, _ in rows_o] + consts_o))
                fn_binds = ", ".join("{0}={0}".format(sym) for sym in all_syms)
                pieces.append('{0} = __import__("types").SimpleNamespace({1})'.format(other.name, fn_binds))
    pieces.extend(code for _, code, _ in in_front)
    shown.extend(ready)
    text = "\n\n\n".join(pieces) + "\n" if pieces else ""
    return text, shown


def calls(code, name):
    """這段程式裡有沒有出現這個函式的名字（當成一個完整的字）。"""
    return re.search(r"\b{}\b".format(re.escape(name)), code) is not None


def whole_and_no_callers(rows, wanted, sending):
    """Rust 的一個檔少一個函式就編不過，所以放在前面的要齊、也不能多（11/25：重考 read_tensor_infos 時前面放了叫它的 read_gguf，
    read_gguf 要的 read_settings 卻不在，整個檔編不過）。rows：這一支過了的每個函式 [(名字, 程式, prompt)]。
    從 prompt 提到的那幾個（wanted）開始：
      會叫到「正在送的那個函式」的不放（它是叫的人，不是被叫的；正在送的那個可能已經重新定義過）；
      留下的每一個，它的程式裡叫到的別的函式也放進來，一直加到沒有新的。
    照 rows 原來的順序交回。"""
    code_of = {name: code for name, code, _ in rows if name != sending}
    reach = {}
    for name in code_of:   # 每個函式一路叫下去會碰到的所有函式
        seen, todo = set(), [name]
        while todo:
            one = todo.pop()
            for other in code_of:
                if other != one and other not in seen and calls(code_of[one], other):
                    seen.add(other)
                    todo.append(other)
        reach[name] = seen
    keep = set()
    for name in wanted:
        if name not in code_of:
            continue
        chain = reach[name] | {name}
        if any(calls(code_of[one], sending) for one in chain):
            continue
        keep |= chain
    return [row for row in rows if row[0] in keep]


def front_text(ready):
    """那幾個函式的程式接起來，考的時候放在前面的那一段字。"""
    return "\n\n\n".join(code for _, code, _ in ready) + "\n"


def prepare(folder, sending, prompt_path):
    """回 (前面的檔, 送出去的 prompt 檔)；沒有已經寫好的函式回 (None, None)。"""
    folder = Path(folder)
    text, ready = everything_in_front(folder, sending, prompt_path)
    if not ready:
        return None, None
    out = folder / "送出的"
    out.mkdir(exist_ok=True)
    front = out / "前面_{}.py".format(sending)
    front.write_text(text, encoding="utf-8")
    sent = out / "prompt_{}.txt".format(sending)
    sent.write_text(with_section(Path(prompt_path).read_text(encoding="utf-8"), section(ready)), encoding="utf-8")
    return front, sent


def main():
    if len(sys.argv) != 4:
        sys.exit(msg("usage: python3 -m zhiyi.pipeline.passed_functions <py folder> <function to send> <prompt file>",
                     "用法：python3 -m zhiyi.pipeline.passed_functions <py 的資料夾> <要送的函式> <prompt 檔>"))
    front, sent = prepare(sys.argv[1], sys.argv[2], sys.argv[3])
    if front:
        print(front)
        print(sent)


if __name__ == "__main__":
    main()
