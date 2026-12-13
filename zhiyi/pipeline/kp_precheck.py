"""KP2B：Prompt 檢查、三語言空殼 precheck 與 check_design 放行。"""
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
import hashlib
import json
import os
import re
import time
from pathlib import Path

THIS_DIR = Path(__file__).resolve().parent
CORE_DIR = THIS_DIR / "core"
from zhiyi.pipeline import case_contract_check   # noqa: E402
from zhiyi.pipeline import property_core   # noqa: E402
from zhiyi.pipeline import precheck_core, python_param_types   # noqa: E402  built with Zhiyi (#30)
from zhiyi import paths as zhiyi_paths   # noqa: E402
from zhiyi.pipeline import function_list   # noqa: E402
from zhiyi.pipeline import passed_functions   # noqa: E402
from zhiyi import data_dir   # noqa: E402
from zhiyi import config as zhiyi_config   # noqa: E402
from zhiyi.config import msg   # noqa: E402
from zhiyi.pipeline import exam   # noqa: E402
from zhiyi.metrics import complexity   # noqa: E402

COMPARE_FILE = "compare紀錄.json"
DEFAULT_MAX_FUNCTIONS_PER_UNIT = 20
_METRIC_EN = {"路數": "paths", "巢狀": "nesting", "行數": "lines"}   # simplicity-score names in English messages
VALID_LANGS = {"python": "python", "py": "python", "rust": "rust", "c": "c"}
VALID_WRITERS = {"gemma4", "gemma4-e4b", "gemma4-base", "deepseek", "config"}
CHEAT_LINE_RE = re.compile(
    r"(?:at\s+most|under|max(?:imum)?|fewer\s+than|no\s+more\s+than|<=)\s*\d+\s*lines"
    r"|不超過\s*\d+\s*行|最多\s*\d+\s*行",
    re.IGNORECASE,
)


from zhiyi.pipeline.kp_prep import *  # noqa: F401,F403
from zhiyi.pipeline.kp_design import *  # noqa: F401,F403

def _parse_prompt_sections(text):
    """檢查標準 4 段式 prompt_<fn>.txt：task / must_do / terms / # job:，回 (info_dict, errors)。"""
    errors = []
    if CHEAT_LINE_RE.search(text):
        errors.append(msg("The prompt uses forbidden wording that squeezes the line count (such as `at most N lines` / `不超過 N 行`); "
                          "when code is over the limit, change the data representation instead of forcing it in the prompt",
                          "Prompt 含有壓縮行數的禁用字眼（如 `at most N lines` / `不超過 N 行`）；超線必須改資料表示法，不准用 Prompt 硬壓"))
    if "# job:" not in text:
        errors.append(msg("Missing the closing `# job: write the ...` section", "缺少結尾 `# job: write the ...` 段落"))

    ns = {}
    code_body = "\n".join(l for l in text.splitlines() if not l.strip().startswith("#"))
    try:
        tree = ast.parse(code_body)
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                key = node.targets[0].id
                if key in ("task", "must_do", "terms"):
                    ns[key] = ast.literal_eval(node.value)
    except Exception as e:
        errors.append(msg(f"The prompt's task / must_do / terms are not valid Python literals: {e}",
                              f"Prompt 的 task / must_do / terms 不是合法的 Python literal 格式：{e}"))
        return ns, errors

    task = ns.get("task")
    if not isinstance(task, dict):
        errors.append(msg("Missing `task = {...}`", "缺少 `task = {...}`"))
    else:
        for req_k in ("def", "gets", "returns"):
            if not str(task.get(req_k, "")).strip():
                errors.append(msg(f"`task` is missing a non-empty `{req_k}`", f"`task` 缺少非空欄位 `{req_k}`"))

    must_do = ns.get("must_do")
    if not isinstance(must_do, list) or not must_do:
        errors.append(msg("Missing a non-empty `must_do = [...]`", "缺少非空的 `must_do = [...]`"))
    else:
        for idx, item in enumerate(must_do, 1):
            if not isinstance(item, dict) or not str(item.get("what", "")).strip():
                errors.append(msg(f"`must_do` item {idx} needs a non-empty `what`", f"`must_do` 第 {idx} 項必須有非空的 `what`"))
            elif "TODO" in str(item.get("what", "")):
                errors.append(msg(f"`must_do` item {idx} still has an unfilled TODO", f"`must_do` 第 {idx} 項仍留有未填完的 TODO"))

    if not isinstance(ns.get("terms"), dict):
        errors.append(msg("Missing `terms = {...}`", "缺少 `terms = {...}`"))

    return ns, errors


# ---------------------------------------------------------------------------
# KP2a empty-shell precheck (#30, rebuilt with Zhiyi; map: examples/dogfood-precheck/structure_map.md)
# The rules live in precheck_core (built by Zhiyi, no language words). This shell only reads files,
# writes one stub per function and runs it through the normal exam runner — the same path as the real exam.
# A stub stops at once with STUB_MARKER, so a case is usable when its call reaches the function body.
# ---------------------------------------------------------------------------
STUB_MARKER = "ZHIYI_STUB"

def _json_param_problems(fn, file):
    """Python cases pass JSON values, so a parameter annotated with a type JSON cannot carry can never get it."""
    return [{"file": file, "case": None, "name": fn["name"], "reason": "param_not_json", "detail": f"{hit['param']}: {hit['annotation']}"}
            for hit in python_param_types.python_param_types(fn["params"])]


# Per language, only what truly differs: display name, tools that must exist, the stub body, and an optional
# design check (no program run). The signature line comes from _canonical_def_sig; the runner is exam.check.
LANGUAGES = {
    "python": {"label": "Python", "tools": [], "stub": '{sig}:\n    raise NotImplementedError("ZHIYI_STUB")\n',
               "design_check": _json_param_problems},
    "rust": {"label": "Rust", "tools": ["rustc"], "stub": '{sig} {{\n    panic!("ZHIYI_STUB")\n}}\n'},
    "c": {"label": "C", "tools": ["gcc"], "stub": "{sig} {{\n    judge1_stub_reached();\n}}\n"},
    "typescript": {"label": "TypeScript", "tools": ["node", "tsc"], "stub": '{sig} {{\n    throw new Error("ZHIYI_STUB");\n}}\n'},
    "go": {"label": "Go", "tools": ["go"], "stub": '{sig} {{\n    panic("ZHIYI_STUB")\n}}\n'},
}

PROBLEM_TEXT = {
    "missing_file": "缺少假例子檔",
    "bad_json": "JSON 語法錯誤",
    "not_object": "內容不是 JSON 物件",
    "wrong_function_name": "「函式」欄位和設計的函式名稱不同",
    "cases_not_list": "「題」必須是 JSON list",
    "too_few_cases": "「題」至少要有 2 題（涵蓋正常與邊界／錯誤），目前題數",
    "case_not_object": "這一題不是 JSON 物件",
    "case_missing_keys": "缺少欄位",
    "args_not_list": "「參數」必須是 JSON list",
    "load_failed": "用空殼考的時候載入／編譯失敗（題目的參數或預期在這個語言裡不合法）",
    "did_not_reach_stub": "呼叫沒有走到函式本體（參數個數、型別或寫法不對）",
    "param_not_json": "參數宣告了 JSON 傳不進去的型別，請改用 JSON 型別（如 `today_iso: str`）",
    "case_contract": "",
}
# The same per-problem reasons in English. Field names of the cases file (函式, 題, 參數) are data, kept as written.
PROBLEM_TEXT_EN = {
    "missing_file": "cases file is missing",
    "bad_json": "JSON syntax error",
    "not_object": "the content is not a JSON object",
    "wrong_function_name": "the \"函式\" field differs from the function name in the design",
    "cases_not_list": "\"題\" must be a JSON list",
    "too_few_cases": "\"題\" needs at least 2 cases (normal plus edge/error); cases now",
    "case_not_object": "this case is not a JSON object",
    "case_missing_keys": "missing fields",
    "args_not_list": "\"參數\" must be a JSON list",
    "load_failed": "loading/compiling failed when the case ran against the stub "
                   "(the case's arguments or expected value are not valid in this language)",
    "did_not_reach_stub": "the call did not reach the function body (wrong argument count, types or syntax)",
    "param_not_json": "a parameter is declared with a type JSON cannot pass; use a JSON type (such as `today_iso: str`)",
    "case_contract": "",
}


def _problem_text(problem):
    where = problem["file"]
    if problem.get("case"):
        where += msg(f" case {problem['case']}", f" 第 {problem['case']} 題")
    if problem.get("name"):
        where += msg(f" ({problem['name']})", f"（{problem['name']}）")
    reason = problem["reason"]
    said = msg(PROBLEM_TEXT_EN.get(reason, reason), PROBLEM_TEXT.get(reason, reason))
    detail = exam.fact_text(problem.get("detail") or "")   # load failures carry the exam's recorded phrases
    return msg(": ", "：").join(part for part in (where, said, detail) if part)


def _raise_problems(problems):
    raise ValueError(msg("precheck failed:\n- ", "precheck 失敗：\n- ") + "\n- ".join(_problem_text(p) for p in problems))


def _read_case_file(path):
    if not path.is_file():
        return {"status": "missing"}
    try:
        return {"status": "ok", "data": json.loads(path.read_text(encoding="utf-8"))}
    except ValueError as e:
        return {"status": "bad_json", "error": str(e)}


def _parsed_design(folder):
    design_path = zhiyi_paths.find_design(folder)
    if not design_path.is_file():
        raise ValueError(msg(f"{design_path} not found", f"找不到 {design_path}"))
    parsed = parse_design_md(design_path.read_text(encoding="utf-8"), strict=True)
    if parsed["errors"]:
        raise ValueError(msg("design.md format errors:\n- ", "設計.md 格式錯誤：\n- ") + "\n- ".join(parsed["errors"]))
    return parsed


def _language_of(lang):
    import shutil
    entry = LANGUAGES.get(lang)
    if entry is None:
        raise ValueError(msg(f"precheck does not support the language: {lang}", f"不支援的預檢語言：{lang}"))
    missing = [tool for tool in entry["tools"] if shutil.which(tool) is None]
    if missing:
        raise ValueError(msg(f"{entry['label']} stub precheck needs tools that are not installed: {', '.join(missing)}",
                             f"{entry['label']} 空殼預檢需要的工具找不到：{', '.join(missing)}"))
    return entry


def _contract_problems(fn, items, file, lang):
    said = case_contract_check.check_exception_format(fn["name"], items)
    said += property_core.cases_problems(fn["name"], items, lang)
    said += case_contract_check.check_spec_key_coverage(fn["name"], fn.get("raw_section") or "", items)
    return [{"file": "", "case": None, "name": None, "reason": "case_contract", "detail": line} for line in said]   # 訊息裡已經有檔名


def _function_problems(folder, fn, lang, entry):
    file = f"cases_{fn['name']}.json"
    items = json.loads((folder / file).read_text(encoding="utf-8"))["題"]
    stub = entry["stub"].format(sig=_canonical_def_sig(fn, lang))
    fakes_path = folder / "假的.py"
    fakes = fakes_path.read_text(encoding="utf-8") if fakes_path.is_file() else ""
    result = exam.check(stub, str(folder / file), fakes=fakes)
    design_check = entry.get("design_check")
    problems = (design_check(fn, file) if design_check else []) + _contract_problems(fn, items, file, lang)
    return problems + precheck_core.runner_problems(file, result, STUB_MARKER)


def precheck_all(folder):
    """KP2a 空殼預檢（五種語言同一套）：題目檔都在、格式對，而且每一題拿空殼去考都「走得到函式本體」。
    走得到＝這一題的呼叫在這個語言裡合法（參數個數、型別、寫法、import 都對）；這件事交給那個語言自己的
    編譯器／執行環境回答（exam 的 runner），這裡不寫任何語言規則。"""
    folder = Path(folder).expanduser().resolve()
    functions = _parsed_design(folder)["functions"]
    names = [fn["name"] for fn in functions]
    case_files = {name: _read_case_file(folder / f"cases_{name}.json") for name in names}
    problems = precheck_core.case_file_problems(names, case_files)
    if problems:
        _raise_problems(problems)
    lang = parse_mode(folder)["language"]
    entry = _language_of(lang)
    for fn in functions:
        problems += _function_problems(folder, fn, lang, entry)
    if problems:
        _raise_problems(problems)
    total = sum(len(case_files[name]["data"]["題"]) for name in names)
    return msg(f"PASS precheck ({entry['label']}, {len(names)} functions, {total} cases)",
               f"PASS precheck（{entry['label']}，{len(names)} 個函式，共 {total} 題）")


def _extract_case_req_ids(item):
    """Extract normalized numeric requirement IDs from a test case's `reqs` or `需求` field."""
    if not isinstance(item, dict):
        return []
    raw = item.get("reqs")
    if raw is None:
        raw = item.get("需求")
    if raw is None:
        return []
    if not isinstance(raw, list):
        raw = [raw]
    out = []
    for tok in raw:
        if isinstance(tok, bool):
            continue
        if isinstance(tok, int):
            if tok > 0:
                out.append(str(tok))
            continue
        m = re.fullmatch(r"\s*(?:REQ-?|R)?(\d+)\s*", str(tok), re.IGNORECASE)
        if m:
            out.append(str(int(m.group(1))))
    return out


def _check_requirement_traceability(folder, winfo, parsed, fn_names, upstream_names):
    """Enforce KP2a requirement traceability across design.md and cases_<fn>.json."""
    reqs = winfo.get("requirements") or []
    if not reqs:
        return []

    errors = []
    covered = parsed.get("covered")
    valid_fn_set = set(fn_names) | set(upstream_names)
    req_to_fns = {}

    if covered is None:
        errors.append(msg(
            "design.md / 設計.md has no requirement mapping section (`## Requirement Coverage` or `## 要求對到哪個函式`); "
            f"map each of the {len(reqs)} numbered requirements in spec.md to a specific function",
            "設計.md / design.md 缺少需求對照段落（`## 要求對到哪個函式` 或 `## Requirement Coverage`），"
            f"必須逐條將 spec.md 的 {len(reqs)} 條編號需求對到具體函式",
        ))
        return errors

    for req_id, req_text in reqs:
        mapped = covered.get(req_id, [])
        valid_mapped = [f for f in mapped if f in valid_fn_set]
        if not valid_mapped:
            snippet = req_text[:80] + ("..." if len(req_text) > 80 else "")
            if mapped:
                errors.append(msg(
                    f"Requirement REQ-{req_id} ({snippet}) maps to {mapped}, which is not in this unit's or an upstream unit's function list",
                    f"需求 REQ-{req_id}（{snippet}）對到的函式 {mapped} 不在本單元或上游函式清單中",
                ))
            else:
                errors.append(msg(
                    f"design.md / 設計.md leaves out requirement REQ-{req_id} ({snippet}); map it to a specific function "
                    f"in the requirement mapping and write it into that function's `- 要做的事：`",
                    f"設計.md / design.md 漏掉需求 REQ-{req_id}（{snippet}），請在需求對照表對應到具體函式並寫入 `- 要做的事：`",
                ))
        else:
            req_to_fns[req_id] = set(valid_mapped)

    # Check that every requirement mapped to a local function is covered by at least one case
    fn_set = set(fn_names)
    case_reqs_by_fn = {}
    for name in fn_names:
        cpath = folder / f"cases_{name}.json"
        if not cpath.is_file():
            continue
        try:
            cdata = json.loads(cpath.read_text(encoding="utf-8"))
        except Exception:
            continue
        ids = set()
        for item in cdata.get("題") or []:
            ids.update(_extract_case_req_ids(item))
        case_reqs_by_fn[name] = ids

    for req_id, req_text in reqs:
        mapped_local = [f for f in req_to_fns.get(req_id, set()) if f in fn_set]
        if not mapped_local:
            continue
        covered_in_mapped = any(req_id in case_reqs_by_fn.get(f, set()) for f in mapped_local)
        if not covered_in_mapped:
            snippet = req_text[:80] + ("..." if len(req_text) > 80 else "")
            errors.append(msg(
                f"No case covers requirement REQ-{req_id} ({snippet}): add at least 1 case to `cases_<fn>.json` "
                f"of {mapped_local} and tag it `\"reqs\": [{int(req_id)}]`",
                f"cases 缺少需求 REQ-{req_id} 覆蓋（{snippet}）：請在 {mapped_local} 的 `cases_<fn>.json` 中至少加 1 題並標註 `\"reqs\": [{int(req_id)}]`",
            ))

    return errors


def max_functions_per_unit() -> int:
    """Return the hard cap on functions per unit (<= 0 disables the cap)."""
    env_val = os.environ.get("ZHIYI_MAX_FUNCTIONS_PER_UNIT")
    if env_val is not None and env_val.strip() != "":
        try:
            return int(env_val.strip())
        except ValueError:
            pass
    try:
        cfg = zhiyi_config.load_config()
        val = (cfg.get("zhiyi") or {}).get("max_functions_per_unit")
        if val is not None:
            return int(val)
    except Exception:
        pass
    return DEFAULT_MAX_FUNCTIONS_PER_UNIT


def _check_max_functions(folder, fn_names, rec):
    """Enforce the per-unit function cap unless disabled, legacy, or already locked unchanged."""
    max_fns = max_functions_per_unit()
    locked_unchanged = rec is not None and rec["函式"] == fn_names
    if max_fns <= 0 or len(fn_names) <= max_fns or _is_legacy_pre_kp_unit(folder) or locked_unchanged:
        return []
    return [msg(
        f"Too many functions in one unit: {len(fn_names)} > {max_fns} (sweet spot: 5–15). "
        f"Large units overflow local 12B cold-auditor reasoning and degrade review accuracy. "
        f"Remove trivial 1-line wrappers (e.g. enum constructors) or split this unit into two cohesive units in structure_map.md.",
        f"單一單元函式數超線：{len(fn_names)} > {max_fns}（建議 5–15 個）。"
        f"過大的單元會撐爆本地 12B 冷審 reasoning 並稀釋審查正確率；請刪除無意義的單行 wrapper（如 enum constructor），或在 structure_map.md 拆成兩個單一職責單元。",
    )]


def check_design(folder):
    """第 2 站檢查點（Architect → Code Builder）：連帶先驗第 1 站 check-prep，再驗單一解析、法、需求覆蓋、compare 門檻、標準 Prompt、三語言 precheck。"""
    folder = Path(folder).expanduser().resolve()
    if not _is_legacy_pre_kp_unit(folder):
        check_prep(folder)
    design_path = zhiyi_paths.find_design(folder)
    if not design_path.is_file():
        raise ValueError(msg(f"Missing {design_path}", f"缺少 {design_path}"))

    errors = []
    try:
        if auto_sort_design_functions(folder):
            scaffold_prompts(folder, overwrite=True)
    except ValueError as e:
        errors.append(str(e))
    parsed = parse_design_md(design_path.read_text(encoding="utf-8"), strict=True)
    errors.extend(parsed["errors"])
    fn_names = [f["name"] for f in parsed["functions"]]

    # 1. 法（若已經鎖過函式清單，不能增減或改名）
    rec = function_list.record_of(folder)
    if rec is not None and rec["函式"] != fn_names:
        errors.append(msg(
            f"Breaks the Law: the locked function list is {rec['函式']}, but design.md now has {fn_names}\n{function_list.law()}",
            f"違反那條法：已鎖定的函式清單為 {rec['函式']}，但目前 設計.md 為 {fn_names}\n{function_list.law()}",
        ))

    # 1b. 單一單元函式數上限（對齊業界模組粒度與本地 12B 冷審注意力區間；已鎖定且未變更的歷史單元不溯及既往）
    errors.extend(_check_max_functions(folder, fn_names, rec))

    # 2. 公開入口與需求可追溯性檢查（spec.md 編號需求 → design.md 函式對照 → cases_<fn>.json 覆蓋）
    words_path = zhiyi_paths.find_spec(folder)
    winfo = {"requirements": [], "required_entrypoints": []}
    upstream_names = {
        o_name
        for other_u in passed_functions.earlier_parts(folder)
        for o_name, _, _ in passed_functions.part_functions(other_u)
    }
    if not words_path.is_file():
        errors.append(msg(f"Missing {words_path}", f"缺少 {words_path}"))
    else:
        winfo = parse_words_md(words_path.read_text(encoding="utf-8"))
        missing_ep = [ep for ep in winfo.get("required_entrypoints", []) if ep not in fn_names and ep not in upstream_names]
        if missing_ep:
            errors.append(msg(
                f"spec.md requires this unit to provide the public entry point(s) {missing_ep}, "
                f"but design.md does not list them as functions",
                f"原話.md 指定本支必須提供公開入口函式 {missing_ep}，但 設計.md 未將其納入函式清單",
            ))
        errors.extend(_check_requirement_traceability(folder, winfo, parsed, fn_names, upstream_names))

    # 3. 標準 Prompt（System Helper 自動從 設計.md 補齊缺失的標準格式）與 compare 門檻
    mode = parse_mode(folder)
    lang = mode["language"]
    limit = _comfort_for_lang(lang)
    comp_path = folder / COMPARE_FILE
    comp_records = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.is_file() else {}

    missing_prompts = [f["name"] for f in parsed["functions"] if not (folder / f"prompt_{f['name']}.txt").is_file()]
    if missing_prompts and not errors:
        scaffold_prompts(folder, overwrite=False, only_fns=missing_prompts)

    for fn in parsed["functions"]:
        name = fn["name"]
        pfile = folder / f"prompt_{name}.txt"
        pns = {}
        if not pfile.is_file():
            errors.append(msg(f"Missing standard prompt: {pfile.name}", f"缺少標準 Prompt：{pfile.name}"))
        else:
            pns, perrs = _parse_prompt_sections(pfile.read_text(encoding="utf-8"))
            for pe in perrs:
                errors.append(msg(f"{pfile.name}: {pe}", f"{pfile.name}：{pe}"))
            task_def = str((pns.get("task") or {}).get("def", "")).strip()
            if task_def and not re.search(rf"\b{re.escape(name)}\b", task_def):
                errors.append(msg(f"task['def'] in {pfile.name} ({task_def!r}) does not contain the function name {name}",
                                  f"{pfile.name} 的 task['def']（{task_def!r}）未包含函式名 {name}"))

        # compare 紀錄（選用工具）：若有紀錄則驗不超線；不強迫每次小修都寫雙草稿跑 compare-save
        if name in comp_records:
            crec = comp_records[name]
            over = [(k, crec[k], v) for k, v in limit.items() if crec.get(k, 0) > v]
            if over:
                errors.append(msg(
                    f"The compare record of function {name} is over the limits "
                    f"({', '.join(f'{_METRIC_EN.get(k, k)} {n} > {v}' for k, n, v in over)}); blocked before the Code Builder",
                    f"函式 {name} 的 compare 紀錄超線（{'、'.join(f'{k} {n} > {v}' for k, n, v in over)}），擋在 Code Builder 前",
                ))

    # 4. 三語言秒級靜態空殼 precheck（零沙盒乾跑）
    precheck_msg = ""
    if not errors:
        try:
            precheck_msg = precheck_all(folder)
        except ValueError as e:
            errors.append(str(e))

    if errors:
        raise ValueError(msg("check-design FAILED (blocked before the Code Builder runs):",
                             "check-design 未通過（擋在 Code Builder 開跑前）：") + "\n- " + "\n- ".join(errors))

    head = msg(f"PASS check-design ({folder.name}: {len(fn_names)} functions; standard format, the Law, "
               "compare limits and precheck all pass)",
               f"PASS check-design（{folder.name}：{len(fn_names)} 個函式全過標準格式、法、compare 門檻與預檢）")
    return (head + "\n" + f"  {precheck_msg.splitlines()[0] if precheck_msg else ''}").rstrip()


AUDIT_PASS_FILE = ".audit_pass.json"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_audit_fingerprint(folder):
    """Compute SHA-256 hashes of spec, design (ignoring `- compare:` metadata), and all cases_*.json."""
    folder = Path(folder).expanduser().resolve()
    hashes = {}
    spec_p = zhiyi_paths.find_spec(folder)
    if spec_p.is_file():
        hashes[spec_p.name] = _sha256_text(spec_p.read_text(encoding="utf-8"))
    design_p = zhiyi_paths.find_design(folder)
    if design_p.is_file():
        norm_lines = [
            line for line in design_p.read_text(encoding="utf-8").splitlines()
            if not line.strip().startswith(("- compare：", "- compare:"))
        ]
        hashes[design_p.name] = _sha256_text("\n".join(norm_lines))
    for cp in sorted(folder.glob("cases_*.json")):
        hashes[cp.name] = _sha256_text(cp.read_text(encoding="utf-8"))
    return hashes


def record_audit_pass(folder, model: str = ""):
    """Persist cryptographic KP2b PASS fingerprint so KP3 build-unit can verify audit passed."""
    folder = Path(folder).expanduser().resolve()
    payload = {
        "verdict": "PASS",
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": str(model or ""),
        "hashes": compute_audit_fingerprint(folder),
    }
    (folder / AUDIT_PASS_FILE).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def clear_audit_pass(folder):
    """Remove any stale KP2b PASS fingerprint when audit returns FLAG."""
    folder = Path(folder).expanduser().resolve()
    p = folder / AUDIT_PASS_FILE
    if p.is_file():
        p.unlink()


def check_audit_pass(folder):
    """Mechanical KP2b -> KP3 gate: block build-unit unless audit passed on the exact current spec/design/cases."""
    folder = Path(folder).expanduser().resolve()
    if _is_legacy_pre_kp_unit(folder):
        return "PASS check-audit (legacy pre-KP unit)"
    pass_file = folder / AUDIT_PASS_FILE
    if not pass_file.is_file():
        raise ValueError(msg(
            f"KP2b not passed (blocked before KP3 build-unit): {folder.name} has no {AUDIT_PASS_FILE} "
            f"(`zhiyi audit` has not passed yet, or the last audit was FLAG). "
            f"Run `zhiyi audit {folder}` and get VERDICT: PASS first.",
            f"KP2b 未通過（擋在 KP3 build-unit 前）：{folder.name} 缺少 {AUDIT_PASS_FILE}（尚未通過 `zhiyi audit` 或上次審查為 FLAG）。"
            f"請先執行 `zhiyi audit {folder}` 取得 VERDICT: PASS。"
        ))
    try:
        data = json.loads(pass_file.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(msg(f"KP2b audit record is corrupt ({AUDIT_PASS_FILE}): {exc}; run `zhiyi audit {folder}` again.",
                             f"KP2b 審查紀錄損毀（{AUDIT_PASS_FILE}）：{exc}；請重新執行 `zhiyi audit {folder}`。")) from exc
    if not isinstance(data, dict) or data.get("verdict") != "PASS" or not isinstance(data.get("hashes"), dict):
        verdict = data.get("verdict") if isinstance(data, dict) else None
        raise ValueError(msg(f"KP2b audit record is not valid (verdict={verdict!r}); run `zhiyi audit {folder}` again.",
                             f"KP2b 審查紀錄無效（verdict={verdict!r}）；請重新執行 `zhiyi audit {folder}`。"))
    saved = data["hashes"]
    current = compute_audit_fingerprint(folder)
    changed = sorted(k for k in set(saved) | set(current) if saved.get(k) != current.get(k))
    if changed:
        raise ValueError(msg(
            f"KP2b audit is stale (blocked before KP3 build-unit): {folder.name} changed after the last audit PASS: "
            f"{changed}. Run `zhiyi audit {folder}` again and get VERDICT: PASS before build-unit.",
            f"KP2b 審查指紋已失效（擋在 KP3 build-unit 前）：{folder.name} 在上次 audit PASS 後有檔案變動 {changed}。"
            f"請重新執行 `zhiyi audit {folder}` 確認 VERDICT: PASS 後再 build-unit。"
        ))
    return msg(f"PASS check-audit ({folder.name}: KP2b fingerprint matches; {len(current)} spec/design/case files unchanged)",
               f"PASS check-audit（{folder.name}：KP2b 審查指紋吻合，{len(current)} 份規格／設計／測資檔無漂移）")


__all__ = [
    'AUDIT_PASS_FILE', 'CHEAT_LINE_RE', 'COMPARE_FILE', 'CORE_DIR', 'THIS_DIR', 'VALID_LANGS', 'VALID_WRITERS',
    '_parse_prompt_sections', 'check_audit_pass', 'check_design', 'clear_audit_pass', 'compute_audit_fingerprint',
    'precheck_all', 'record_audit_pass',
]
