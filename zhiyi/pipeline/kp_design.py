"""KP2A：設計.md 解析、compare 門檻與 Prompt 編譯。"""
"""關鍵點：judge1.0 從 kai → Maintainer → Architect → Code Builder → System → Product 的四道標準檢查點與對帳器。

核心原則（kai 12/03）：
- 不檢查所有細節，只守關鍵檢查點（Key Points），人跟系統讀同一套標準 .md。
- Core 與 Add-on 切開：
  1. check_prep(folder)      ：kai → Maintainer → Architect 放行檢查（比對產品驗收.json 並驗施工準備）。
  2. compare_save(...)       ：Architect 事前用簡單分數比兩種草稿，超線當場紅燈擋下，過線存進 compare紀錄.json 並同步 設計.md。
  3. scaffold_prompts(folder)：System 當幫手，從 設計.md 自動生出標準 4 段式 prompt_<fn>.txt 骨架。
  4. check_design(folder)    ：Architect → Code Builder 放行檢查（單一 設計.md 解析器、法、需求覆蓋、compare 門檻、Prompt 禁塞行數、Rust/Python/C 空殼 precheck）。
  5. check_post_drift(folder)：Code Builder 跑完後，拿實際寫出的程式分數對比 compare紀錄.json，抓出超線與預估落差警告 kai 與 Maintainer，失敗時給出明確歸因路由。
"""
import ast
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

THIS_DIR = Path(__file__).resolve().parent
CORE_DIR = THIS_DIR / "core"
from zhiyi.pipeline import direct_code_pack   # noqa: E402
from zhiyi.pipeline import function_list   # noqa: E402
from zhiyi.pipeline import passed_functions   # noqa: E402
from zhiyi import data_dir   # noqa: E402
from zhiyi.pipeline import exam   # noqa: E402
from zhiyi.metrics import complexity   # noqa: E402
from zhiyi import config as zhiyi_config   # noqa: E402
from zhiyi.config import msg   # noqa: E402
from zhiyi.pipeline import design_parser   # noqa: E402

COMPARE_FILE = "compare紀錄.json"
_METRIC_EN = {"路數": "paths", "巢狀": "nesting", "行數": "lines"}   # simplicity-score names in English messages
VALID_LANGS = {
    "python": "python",
    "py": "python",
    "rust": "rust",
    "c": "c",
    "typescript": "typescript",
    "ts": "typescript",
    "go": "go",
}
VALID_WRITERS = {"gemma4", "gemma4-e4b", "gemma4-base", "deepseek", "config"}
CHEAT_LINE_RE = re.compile(
    r"(?:at\s+most|under|max(?:imum)?|fewer\s+than|no\s+more\s+than|<=)\s*\d+\s*lines"
    r"|不超過\s*\d+\s*行|最多\s*\d+\s*行",
    re.IGNORECASE,
)


from zhiyi.pipeline.kp_prep import *  # noqa: F401,F403

NO_PARAM_TOKENS = frozenset({
    "", "無", "无", "沒有", "没有", "無參數", "无参数",
    "none", "void", "no args", "no arguments", "empty",
})

DESIGN_ZERO_ARG_RULE = (
    "For zero-parameter functions, write `- 拿到：無` (or `- 拿到：none`)."
)


def _is_no_param_marker(raw: str) -> bool:
    """Return True when a `- 拿到：` or `- 交出：` string means zero parameters / void."""
    return design_parser.is_no_param_marker(raw)


def parse_design_md(text, strict=False):
    """全系統唯一一套 設計.md 解析器（由 Zhiyi KP1–KP4 建置的 design_parser 接手）。"""
    return design_parser.parse_design_md(text, strict=strict, lang=zhiyi_config.get_lang())


def _comfort_for_lang(lang):
    return complexity.COMFORT_RUST if lang in ("rust", "c", "go", "typescript") else complexity.COMFORT


def _measure_code_for_lang(code, lang, fn_name=None):
    try:
        if lang == "rust":
            rows = complexity.measure_rust(code, fn_name) if fn_name else complexity.measure_rust(code)
            sfn = complexity.structure_rust
        elif lang == "c":
            rows = complexity.measure_c(code, fn_name) if fn_name else complexity.measure_c(code)
            sfn = complexity.structure_c
        elif lang == "typescript":
            rows = complexity.measure_ts(code, fn_name) if fn_name else complexity.measure_ts(code)
            sfn = complexity.structure_ts
        elif lang == "go":
            rows = complexity.measure_go(code, fn_name) if fn_name else complexity.measure_go(code)
            sfn = complexity.structure_go
        else:
            rows = complexity.measure(code)
            if fn_name:
                rows = [r for r in rows if r["def"] == fn_name]
            sfn = complexity.structure
    except SyntaxError as e:
        raise ValueError(msg(f"Syntax error in the draft (line {e.lineno}): {e.msg}",
                             f"草稿語法錯誤（第 {e.lineno} 行）：{e.msg}")) from None
    if not rows:
        return None, ""
    target = rows[0]
    return target, sfn(code, target["def"])


def _lang_from_ext_or_folder(path, folder):
    ext = Path(path).suffix.lower()
    if ext == ".rs":
        return "rust"
    if ext in (".c", ".h"):
        return "c"
    if ext in (".ts", ".tsx", ".mts"):
        return "typescript"
    if ext == ".go":
        return "go"
    if ext == ".py":
        return "python"
    return parse_mode(folder)["language"]


def _compare_draft_limit(lang):
    """compare-save 事前草稿安全門檻（留緩衝給實作邊界，避免草稿貼紅線一進寫碼就超標）。"""
    if lang in ("rust", "c", "go", "typescript"):
        return {"路數": 8, "巢狀": 3, "行數": 35}
    return {"路數": 4, "巢狀": 3, "行數": 20}


def compare_save(folder, fn_name, path_a, path_b):
    """Architect 事前 compare 門檻：量草稿 A 與 B，挑最簡且在標準線內的一方寫入 compare紀錄.json 並更新 設計.md；兩邊都超線直接擋下。"""
    folder = Path(folder).expanduser().resolve()
    pa, pb = Path(path_a).expanduser().resolve(), Path(path_b).expanduser().resolve()
    for p in (pa, pb):
        if not p.is_file():
            raise ValueError(msg(f"Draft file not found: {p}", f"找不到草稿檔：{p}"))

    candidates = []
    for label, p in (("A", pa), ("B", pb)):
        lang = _lang_from_ext_or_folder(p, folder)
        code = p.read_text(encoding="utf-8")
        row, stxt = _measure_code_for_lang(code, lang, fn_name)
        if row is None:
            row, stxt = _measure_code_for_lang(code, lang, None)
        if row is None:
            raise ValueError(msg(f"No function found in draft {label} ({p.name})",
                                 f"草稿 {label}（{p.name}）裡讀不到任何函式"))
        limit = _compare_draft_limit(lang)
        beyond = [msg(f"{_METRIC_EN.get(k, k)} {row[k]} > {v}", f"{k} {row[k]} > {v}")
                  for k, v in limit.items() if row[k] > v]
        if lang == "python":
            tree = ast.parse(code)
            target_nodes = [
                n for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and (fn_name is None or n.name == fn_name)
            ]
            if target_nodes:
                fnode = target_nodes[0]
                nested_defs = [
                    sub.name for sub in ast.walk(fnode)
                    if sub is not fnode and isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                if nested_defs:
                    beyond.append(msg(f"nested def ({', '.join(nested_defs)})",
                                      f"含巢狀 def（{', '.join(nested_defs)}）"))
                fn_lines = code.splitlines()[fnode.lineno - 1:getattr(fnode, "end_lineno", len(code.splitlines()))]
                max_len = max((len(l) for l in fn_lines), default=0)
                if max_len > 160:
                    beyond.append(msg(f"a line is {max_len} characters > 160 (do not squeeze code onto one line to dodge the line count)",
                                      f"單行長 {max_len} > 160（禁止硬擠單行規避行數）"))
        candidates.append({
            "label": label,
            "path": p,
            "lang": lang,
            "row": row,
            "struct": stxt,
            "beyond": beyond,
            "limit": limit,
        })

    valid = [c for c in candidates if not c["beyond"]]
    detail_lines = [
        msg(
            f"  Option {c['label']} ({c['path'].name}): paths {c['row']['路數']}, nesting {c['row']['巢狀']}, "
            f"lines {c['row']['行數']} | "
            + ("over: " + ", ".join(c["beyond"]) if c["beyond"] else "within the limits")
            + f" | {c['struct']}",
            f"  做法 {c['label']}（{c['path'].name}）：路數 {c['row']['路數']}、巢狀 {c['row']['巢狀']}、行數 {c['row']['行數']}｜"
            + ("超過：" + "、".join(c["beyond"]) if c["beyond"] else "在線內")
            + f"｜{c['struct']}",
        )
        for c in candidates
    ]
    if not valid:
        raise ValueError(
            msg(f"compare-save blocked (red light): both drafts of {fn_name} are over the simplicity score limits; "
                f"try a more basic data representation and run it again:\n",
                f"compare-save 紅燈擋下：{fn_name} 的兩種草稿都超過簡單分數標準線，請換更基本的資料表示法後再試：\n")
            + "\n".join(detail_lines)
        )

    winner = min(valid, key=lambda c: (c["row"]["路數"], c["row"]["巢狀"], c["row"]["行數"]))
    comp_dir = folder / ".compare"
    comp_dir.mkdir(exist_ok=True)
    ext_map = {"python": ".py", "rust": ".rs", "c": ".c"}
    saved_draft = comp_dir / f"{fn_name}{ext_map.get(winner['lang'], winner['path'].suffix)}"
    saved_draft.write_text(winner["path"].read_text(encoding="utf-8"), encoding="utf-8")

    rec_path = folder / COMPARE_FILE
    records = json.loads(rec_path.read_text(encoding="utf-8")) if rec_path.is_file() else {}
    records[fn_name] = {
        "winner": winner["label"],
        "file": winner["path"].name,
        "語言": winner["lang"],
        "路數": winner["row"]["路數"],
        "巢狀": winner["row"]["巢狀"],
        "行數": winner["row"]["行數"],
        "結構": winner["struct"],
        "時間": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    rec_path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 若 設計.md 已有該函式段落，自動同步 `- compare：` 那一行
    from zhiyi import paths as zhiyi_paths
    design_path = zhiyi_paths.find_design(folder)
    if design_path.is_file():
        _sync_compare_line_in_design(design_path, fn_name, records[fn_name])

    return (
        msg(f"PASS compare-save ({fn_name} -> option {winner['label']}: paths {winner['row']['路數']}, "
            f"nesting {winner['row']['巢狀']}, lines {winner['row']['行數']}; saved to {COMPARE_FILE})\n",
            f"PASS compare-save（{fn_name} → 選做法 {winner['label']}：路數 {winner['row']['路數']}、巢狀 {winner['row']['巢狀']}、行數 {winner['row']['行數']}，已存入 {COMPARE_FILE}）\n")
        + "\n".join(detail_lines)
    )


def _sync_compare_line_in_design(design_path, fn_name, rec):
    lines = design_path.read_text(encoding="utf-8").splitlines()
    newline_txt = f"- compare：路數 {rec['路數']}、巢狀 {rec['巢狀']}、行數 {rec['行數']}（勝出：{rec['winner']}）"
    in_fn = False
    replaced = False
    insert_at = None
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("### "):
            if in_fn:
                insert_at = i
                break
            if s[4:].strip().strip("`") == fn_name:
                in_fn = True
                continue
        elif in_fn and line.startswith("## "):
            insert_at = i
            break
        if in_fn and (s.startswith("- compare：") or s.startswith("- compare:")):
            lines[i] = newline_txt
            replaced = True
            break
    if in_fn and not replaced:
        pos = insert_at if insert_at is not None else len(lines)
        while pos > 0 and lines[pos - 1].strip() == "":
            pos -= 1
        lines.insert(pos, newline_txt)
    if in_fn:
        design_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _canonical_def_sig(fn_info, lang):
    name, params, ret = fn_info["name"], fn_info["params"], fn_info["ret"]
    if lang == "rust":
        if ret:
            return f"pub fn {name}({params}) -> {ret}"
        return f"pub fn {name}({params})"
    if lang == "c":
        c_ret = ret if ret else "void"
        c_params = params if params else "void"
        return f"{c_ret} {name}({c_params})"
    if lang == "typescript":
        return f"export function {name}({params}): {ret}" if ret else f"export function {name}({params})"
    if lang == "go":
        return f"func {name}({params}) {ret}" if ret else f"func {name}({params})"
    # python: strip type annotations like `x: dict[str, list[str]]` -> `x`
    return f"def {name}({', '.join(_python_param_names(params))})"


def _python_param_names(params):
    """Parameter names of a Python signature, annotations and defaults dropped (AST first, bracket-aware split as fallback)."""
    if not params:
        return []
    try:
        fn_args = ast.parse(f"def _f({params}):\n    pass\n").body[0].args
    except SyntaxError:
        return _split_param_names(params)
    names = [a.arg for a in fn_args.args]
    if fn_args.vararg:
        names.append(f"*{fn_args.vararg.arg}")
    names.extend(a.arg for a in fn_args.kwonlyargs)
    if fn_args.kwarg:
        names.append(f"**{fn_args.kwarg.arg}")
    return names


def _split_param_names(params):
    names = []
    for chunk in _split_top_level_commas(params):
        arg = chunk.split(":", 1)[0].split("=", 1)[0].strip()
        if arg:
            names.append(arg)
    return names


def _split_top_level_commas(text):
    """Split on commas outside (), [] and {}."""
    depth, cur, chunks = 0, [], []
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            chunks.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    chunks.append("".join(cur))
    return chunks


def _is_legacy_pre_kp_unit(folder):
    """相容保護：僅 2026-12-03 23:00 以前已經跑過 場.jsonl 且尚無 結構圖.md 的舊專案單元才算歷史單元；所有新單元一律無豁免。"""
    folder = Path(folder).expanduser().resolve()
    if find_structure_map(folder) is not None:
        return False
    runs_path = folder / "場.jsonl"
    if not runs_path.is_file():
        return False
    for line in runs_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                t = json.loads(line).get("時間", "")
                return bool(t) and t < "2026-12-03 23:00"
            except Exception:
                return False
    return False


def _split_todo_steps(todo_text):
    """將 設計.md 的 `- 要做的事：` 切成乾淨的步驟清單（支援換行條列或頂層分號 `；` 切分，不切破反引號或括號內分號）。"""
    lines = [l.lstrip("- ").strip() for l in todo_text.splitlines() if l.strip()]
    steps = []
    for line in lines:
        buf, in_bt, depth = [], False, 0
        for ch in line:
            if ch == "`":
                in_bt = not in_bt
                buf.append(ch)
            elif not in_bt and ch in ("(", "（", "[", "{"):
                depth += 1
                buf.append(ch)
            elif not in_bt and ch in (")", "）", "]", "}") and depth > 0:
                depth -= 1
                buf.append(ch)
            elif not in_bt and depth == 0 and ch == "；":
                part = "".join(buf).strip()
                if part:
                    steps.append(part)
                buf = []
            else:
                buf.append(ch)
        tail = "".join(buf).strip()
        if tail:
            steps.append(tail)
    return steps or [todo_text.strip()]


def auto_sort_design_functions(folder):
    """System 事前自動協調呼叫順序：若 設計.md 尚未鎖定函式清單，自動將被呼叫的同支函式排到呼叫者前面；若有互叫循環則丟 ValueError。"""
    folder = Path(folder).expanduser().resolve()
    if function_list.record_of(folder) is not None:
        return False
    from zhiyi import paths as zhiyi_paths
    design_path = zhiyi_paths.find_design(folder)
    if not design_path.is_file():
        return False
    raw_text = design_path.read_text(encoding="utf-8")
    parsed = parse_design_md(raw_text, strict=False)
    fns = parsed["functions"]
    if len(fns) <= 1:
        return False

    names = [f["name"] for f in fns]
    idx_of = {n: i for i, n in enumerate(names)}
    deps = {n: set() for n in names}
    rdeps = {n: set() for n in names}
    for f in fns:
        caller = f["name"]
        body = f["todo"] + "\n" + f["example"]
        for cand in names:
            if cand != caller and re.search(rf"\b{re.escape(cand)}\b", body):
                deps[caller].add(cand)
                rdeps[cand].add(caller)

    import heapq
    in_deg = {n: len(deps[n]) for n in names}
    ready = [idx_of[n] for n in names if in_deg[n] == 0]
    heapq.heapify(ready)
    ordered_names = []
    while ready:
        i = heapq.heappop(ready)
        n = names[i]
        ordered_names.append(n)
        for user in rdeps[n]:
            in_deg[user] -= 1
            if in_deg[user] == 0:
                heapq.heappush(ready, idx_of[user])

    if len(ordered_names) != len(names):
        cyc = [n for n in names if n not in ordered_names]
        raise ValueError(msg(f"design.md: the functions call each other in a cycle: {cyc}",
                             f"設計.md 函式之間出現互相呼叫循環：{cyc}"))

    if ordered_names == names:
        return False

    # 重組 ## 函式 區段內的函式區塊順序，其餘段落原封不動保留
    lines = raw_text.splitlines()
    fn_map = {f["name"]: f["raw_section"] for f in fns}
    first_line = next(i for i, l in enumerate(lines) if l.strip() == fns[0]["raw_section"].splitlines()[0].strip())
    last_sec_lines = fns[-1]["raw_section"].splitlines()
    last_start = max(i for i, l in enumerate(lines) if l.strip() == last_sec_lines[0].strip())
    last_end = last_start + len(last_sec_lines)
    while last_end < len(lines) and lines[last_end].strip() == "":
        last_end += 1

    rebuilt = lines[:first_line] + ["\n\n".join(fn_map[n] for n in ordered_names), ""] + lines[last_end:]
    design_path.write_text("\n".join(rebuilt).rstrip("\n") + "\n", encoding="utf-8")
    return True


def _py_str_lit(s):
    """回傳合法 Python 字串常值；含反斜線時優先用 raw string 避免 repr() 雙重跳脫誤導小模型。"""
    if "\\" in s and not s.endswith("\\"):
        if "'" not in s and "\n" not in s:
            return f"r'{s}'"
        if "'''" not in s and not s.endswith("'"):
            return f"r'''{s}'''"
    return repr(s)


def scaffold_prompts(folder, overwrite=False, only_fns=None):
    """System Compiler：先驗 check-prep 並自動校正呼叫順序，再從 設計.md 一對一編譯出標準 4 段 prompt_<fn>.txt。"""
    folder = Path(folder).expanduser().resolve()
    if not _is_legacy_pre_kp_unit(folder):
        check_prep(folder)
    from zhiyi import paths as zhiyi_paths
    design_path = zhiyi_paths.find_design(folder)
    if not design_path.is_file():
        raise ValueError(msg(f"{design_path} not found; write design.md first",
                             f"找不到 {design_path}，請先寫好 設計.md"))
    auto_sort_design_functions(folder)
    parsed = parse_design_md(design_path.read_text(encoding="utf-8"), strict=True)
    if parsed["errors"]:
        raise ValueError(msg("design.md is not in the right format, so the prompts cannot be compiled:\n- ",
                             "設計.md 格式未過，無法編譯 Prompt：\n- ") + "\n- ".join(parsed["errors"]))

    lang = parse_mode(folder)["language"]
    speak = {"python": "Python", "rust": "Rust", "c": "C", "typescript": "TypeScript", "go": "Go"}[lang]
    imp_txt = ""
    if lang == "python" and (folder / "import.txt").is_file():
        imp_txt = " | Exact import.txt lines: " + "; ".join(
            l.strip() for l in (folder / "import.txt").read_text(encoding="utf-8").splitlines() if l.strip()
        )
    elif lang == "typescript" and (folder / "types.ts").is_file():
        imp_txt = " | Shared types.ts is already in scope (do NOT re-import or redefine types)."
    elif lang == "go" and (folder / "types.go").is_file():
        imp_txt = " | Shared package/imports/types from types.go are already in scope (do NOT write package or import declarations)."
    lang_rule = {
        "rust": "Shared types and imports from 型別.rs are already in scope. Do NOT redefine shared types, do NOT write `use` statements, do NOT use `unsafe`, do NOT use `unwrap()` or `expect()`, no extra comments, and do NOT invent filters/conditions not in must_do.",
        "c": "Shared headers and types from 型別.h are already in scope. Do NOT write `main()`, no extra comments, and do NOT invent filters/conditions not in must_do.",
        "typescript": f"Write ONLY `export function <name>(...)` in clean TypeScript (strictly Node.js native strip-types compatible: NO enums, NO namespaces, NO parameter properties, NO external npm imports){imp_txt} Do NOT run code at top level; NO extra comments, and do NOT invent filters/conditions not in must_do.",
        "go": f"Write ONLY the Go function definition (`func <name>(...) ...`){imp_txt} Do NOT write `package`, `import`, or `main()`; NO extra comments, and do NOT invent filters/conditions not in must_do.",
        "python": f"Imports from import.txt are already in scope{imp_txt}. Write ONLY the function definition; do NOT run code at top level; NO docstrings, NO extra comments, and do NOT invent filters/conditions not in must_do.",
    }[lang]

    comp_path = folder / COMPARE_FILE
    comp_records = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.is_file() else {}
    only_set = set(only_fns) if only_fns is not None else None

    created, kept = [], []
    fn_list = parsed["functions"]
    all_fn_sigs = [(f["name"], _canonical_def_sig(f, lang)) for f in fn_list]
    for idx, fn in enumerate(fn_list):
        name = fn["name"]
        pfile = folder / f"prompt_{name}.txt"
        if only_set is not None and name not in only_set:
            if pfile.is_file():
                kept.append(name)
                continue
        elif pfile.is_file() and not overwrite:
            kept.append(name)
            continue
        def_sig = _canonical_def_sig(fn, lang)
        called_by = fn_list[idx + 1]["name"] if idx + 1 < len(fn_list) else "caller"
        ex_lines = [l.lstrip("- ").strip() for l in fn["example"].splitlines() if l.strip()]
        example_all = "；".join(ex_lines) if ex_lines else fn["example"].strip()
        todo_steps = _split_todo_steps(fn["todo"])
        must_items = [
            f"    {{\"what\": {_py_str_lit(step_txt)}}},"
            for step_txt in todo_steps
        ]
        terms_lines = [f"    \"scope\": {repr(lang_rule)},"]
        upstream_sigs = direct_code_pack.select_upstream_sigs(
            all_fn_sigs, name, fn["todo"] + "\n" + fn["example"]
        )
        if upstream_sigs:
            terms_lines.append(f"    \"upstream\": {repr('; '.join(upstream_sigs))},")
        if name in comp_records:
            crec = comp_records[name]
            struct_detail = crec.get("結構") or ""
            struct_note = (
                f"Keep structure flat and simple (compare winner {crec.get('winner')}: "
                f"路數={crec.get('路數')}, 巢狀={crec.get('巢狀')}, 行數={crec.get('行數')}"
                + (f", {struct_detail}" if struct_detail else "")
                + f"): {fn['compare']}"
            )
            ext_map = {"python": ".py", "rust": ".rs", "c": ".c", "typescript": ".ts", "go": ".go"}
            draft_path = folder / ".compare" / f"{name}{ext_map.get(lang, '.py')}"
            if draft_path.is_file():
                draft_lines = [l.rstrip() for l in draft_path.read_text(encoding="utf-8").splitlines() if l.strip()]
                if draft_lines and len(draft_lines) <= 45:
                    struct_note += "\nReference flat layout from compare winner (keep equivalent simplicity):\n" + "\n".join(draft_lines)
            terms_lines.append(f"    \"structure\": {repr(struct_note)},")
        content = (
            "task = {\n"
            f"    \"def\": {repr(def_sig)},\n"
            f"    \"gets\": {repr(fn['gets_raw'])},\n"
            f"    \"returns\": {repr(fn['returns_raw'])},\n"
            f"    \"example\": {_py_str_lit(example_all)},\n"
            f"    \"called_by\": {repr(called_by)},\n"
            "}\n\n"
            "must_do = [\n"
            + "\n".join(must_items) + "\n"
            "]\n\n"
            "terms = {\n"
            + "\n".join(terms_lines) + "\n"
            "}\n\n"
            f"# job: write the {speak} function in task. Do each item in must_do.\n"
        )
        pfile.write_text(content, encoding="utf-8")
        created.append(name)

    return msg(
        f"scaffold-prompts done ({folder.name}, {speak}): "
        f"compiled {len(created)} ({', '.join(created) or 'none'}), kept {len(kept)} ({', '.join(kept) or 'none'})",
        f"scaffold-prompts 完成（{folder.name}，{speak}）："
        f"編譯 {len(created)} 份（{'、'.join(created) or '無'}），保留 {len(kept)} 份（{'、'.join(kept) or '無'}）",
    )

__all__ = ['CHEAT_LINE_RE', 'COMPARE_FILE', 'CORE_DIR', 'THIS_DIR', 'VALID_LANGS', 'VALID_WRITERS', '_canonical_def_sig', '_comfort_for_lang', '_compare_draft_limit', '_is_legacy_pre_kp_unit', '_lang_from_ext_or_folder', '_measure_code_for_lang', '_split_todo_steps', '_sync_compare_line_in_design', 'auto_sort_design_functions', 'compare_save', 'parse_design_md', 'scaffold_prompts']
