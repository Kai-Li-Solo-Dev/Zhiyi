"""KP1：施工準備與契約讀取（模式.txt、結構圖.md、原話.md、產品驗收.json）。"""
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
from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi import paths as zhiyi_paths  # noqa: E402
from zhiyi.pipeline import function_list   # noqa: E402


def _t(en: str, zh: str) -> str:
    return zh if zhiyi_config.get_lang() == "zh-TW" else en
from zhiyi.pipeline import passed_functions   # noqa: E402
from zhiyi import data_dir   # noqa: E402
from zhiyi.pipeline import exam   # noqa: E402
from zhiyi.metrics import complexity   # noqa: E402

COMPARE_FILE = "compare紀錄.json"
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


def parse_mode(folder):
    """讀取本資料夾與上一層 ../mode.txt 或 ../模式.txt（本層優先覆蓋上一層），回 dict（含 language, writer, structure_map）。"""
    folder = Path(folder).expanduser().resolve()
    raw = {}
    base_for_key = {}
    for candidate in zhiyi_paths.find_mode_files(folder):
        for line in candidate.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            sep = "：" if ("：" in s and (":" not in s or s.index("：") < s.index(":"))) else (":" if ":" in s else None)
            if not sep:
                continue
            k, v = s.split(sep, 1)
            k, v = k.strip(), v.strip()
            if v:
                raw[k] = v
                base_for_key[k] = candidate.parent
    if "誰寫" not in raw and "writer" not in raw and (folder / "本機AI.txt").is_file():
        raw["誰寫"] = (folder / "本機AI.txt").read_text(encoding="utf-8").strip()

    lang_raw = (raw.get("language") or raw.get("lang") or raw.get("語言") or "python").lower()
    writer_raw = (raw.get("writer") or raw.get("誰寫") or "gemma4").lower()
    smap = None
    for smap_key in ("structure_map", "結構圖"):
        if smap_key in raw:
            p = Path(raw[smap_key]).expanduser()
            smap = p if p.is_absolute() else (base_for_key[smap_key] / p).resolve()
            break
    return {
        "language_raw": lang_raw,
        "language": VALID_LANGS.get(lang_raw, lang_raw),
        "writer": writer_raw,
        "structure_map": smap,
        "raw": raw,
    }


def find_structure_map(folder):
    """依序找：mode.txt/模式.txt 指定 → ../structure_map.md|結構圖.md → ./structure_map.md|結構圖.md → ../../；找不到回 None。"""
    folder = Path(folder).expanduser().resolve()
    mode = parse_mode(folder)
    if mode["structure_map"] is not None:
        return mode["structure_map"]
    for base in (folder.parent, folder, folder.parent.parent):
        cand = zhiyi_paths.find_structure_map(base)
        if cand.is_file():
            return cand
    return None


from zhiyi.pipeline import structure_map_parser as _smap_parser

_SMAP_EN_RULES = (
    (re.compile(r'^結構圖\.md / structure_map\.md 缺少或空白段落：「## (.+)」$'),
     'structure_map.md / 結構圖.md is missing a section, or it is empty: "## \\1"'),
    (re.compile(r'^結構圖\.md「(.+)」段落仍含「沒讀」，必須實際讀過才能開工$'),
     'structure_map.md: the "\\1" section still says "沒讀" (TODO: unread); read it for real before work starts'),
    (re.compile(r'^結構圖\.md / structure_map\.md「拆成的單元 / Units」沒有讀到任何標準單元列.*$'),
     'structure_map.md / 結構圖.md: no standard unit line found under "Units / 拆成的單元" (format: `1. <unit> (lang: python | deps: none): responsibility`)'),
    (re.compile(r'^結構圖\.md 單元名稱重複：「(.+)」$'),
     'structure_map.md: duplicate unit name "\\1"'),
    (re.compile(r'^結構圖\.md 單元「(.+)」依賴未知的單元「(.+)」$'),
     'structure_map.md: unit "\\1" depends on an unknown unit "\\2"'),
    (re.compile(r'^結構圖\.md 單元依賴出現循環（涉及「(.+)」）$'),
     'structure_map.md: the unit dependencies form a cycle (involving "\\1")'),
)


def _localize_smap_error(msg: str) -> str:
    if zhiyi_config.get_lang() == "zh-TW":
        return msg
    for pat, repl in _SMAP_EN_RULES:
        if pat.match(msg):
            return pat.sub(repl, msg)
    return msg


def parse_structure_map(text):
    """解析標準 structure_map.md / 結構圖.md 4 大段，回 {"sections": {...}, "units": [...], "errors": [...]}。"""
    res = _smap_parser.parse_structure_map(text)
    res["errors"] = [_localize_smap_error(e) for e in res["errors"]]
    return res


def parse_words_md(text):
    """解析標準 原話.md，回 {"goal": str, "scope": str, "requirements": [(num, text)], "errors": [...]}。"""
    sections = {}
    current = None
    for line in text.splitlines():
        if line.startswith("#") and not line.startswith("###"):
            if line.startswith("# ") and current is None:
                continue
            current = line.lstrip("#").strip()
            sections[current] = []
        elif current is not None:
            sections[current].append(line)

    goal, scope, req_lines = "", "", []
    for title, body_lines in sections.items():
        body = "\n".join(body_lines).strip()
        low = title.lower()
        if any(k in low for k in ("原話", "背景", "終點", "目標", "goal", "overview", "intent")):
            goal = (goal + "\n" + body).strip()
        if any(k in low for k in ("範圍", "邊界", "留下", "scope", "boundar", "non-goal")):
            scope = (scope + "\n" + body).strip()
        if "要求" in title or "requirement" in low:
            req_lines.extend(body_lines)

    reqs = []
    seen_req_ids = set()
    for line in req_lines:
        m = re.match(r"^\s*(?:[-*]\s*)?(?:\[?REQ-?(\d+)\]?|(\d+))\s*[.、:：)\]]\s*(.+)$", line, re.IGNORECASE)
        if m:
            num_raw = m.group(1) or m.group(2)
            req_id = str(int(num_raw))
            if req_id not in seen_req_ids:
                seen_req_ids.add(req_id)
                reqs.append((req_id, m.group(3).strip()))

    req_fns = []
    for line in scope.splitlines():
        low_s = line.lower()
        if any(k in low_s for k in ("不管", "不負責", "zero ", "no ", "never ", "do not ", "don't ", "forbid", "prohibit")):
            continue
        for tok in _extract_backticks(line):
            m_fn = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*\(", tok)
            if m_fn and m_fn.group(1) not in req_fns:
                req_fns.append(m_fn.group(1))
    for _, rtxt in reqs:
        for m_prov in re.finditer(r"提供\s*`([A-Za-z_][A-Za-z0-9_]*)\s*\(", rtxt):
            if m_prov.group(1) not in req_fns:
                req_fns.append(m_prov.group(1))

    errors = []
    if not goal:
        errors.append(_t("spec.md is missing a \"## Goal\" section (原話與終點 / background / goal)",
                         "原話.md 缺少「## 原話與終點」（或背景／目標）段落"))
    if not scope:
        errors.append(_t("spec.md is missing a \"## Scope\" section (範圍與邊界)",
                         "原話.md 缺少「## 範圍與邊界」段落"))
    if not reqs:
        errors.append(_t("spec.md: the \"## Requirements\" section (要求) has no numbered requirements (format: `1. ...`)",
                         "原話.md「## 要求」段落沒有編號要求（格式：`1. ...`）"))
    return {"goal": goal, "scope": scope, "requirements": reqs, "required_entrypoints": req_fns, "errors": errors}


def product_result(map_path):
    """讀這次交工的產品驗收（acceptance.json 或 產品驗收.json）；比較下游結果，格式與施工設定另驗。"""
    path = zhiyi_paths.find_acceptance(map_path.parent)
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(_t(f"Back to the Maintainer: cannot read {path} ({exc})",
                              f"退回 Maintainer：無法讀取 {path}（{exc}）")) from exc
    case = report.get("case") if isinstance(report, dict) else None
    if not isinstance(case, str) or not case.strip():
        case = report.get("案例") if isinstance(report, dict) else None
    if not isinstance(case, str) or not case.strip():
        raise ValueError(_t("Back to the Maintainer: acceptance.json / 產品驗收.json has no recognizable case (case / 案例)",
                            "退回 Maintainer：產品驗收 / acceptance.json 缺少可辨認的案例（case / 案例）"))
    pending_key = "pending_decision" if "pending_decision" in report else ("待決結果" if "待決結果" in report else None)
    if pending_key:
        choices = report[pending_key]
        if (not isinstance(choices, list) or len(choices) < 2
                or not all(isinstance(x, str) and x.strip() for x in choices)
                or len({x.strip() for x in choices}) < 2):
            raise ValueError(_t(f"Back to the Maintainer: {case} must list at least two different product results",
                                f"退回 Maintainer：{case} 需要列出不同的產品結果"))
        raise ValueError(_t(f"For the Human Owner to decide: {case} | " + " or ".join(choices),
                            f"交 Human Owner 決定：{case}｜" + " 或 ".join(choices)))

    mode = report.get("method") or report.get("方式")
    if mode not in ("實跑", "紙上", "real_run", "dry_run"):
        raise ValueError(_t(f"Back to the Maintainer: {case} must say whether it is a real run or a dry run (method: real_run / dry_run)",
                            f"退回 Maintainer：{case} 需要標明實跑或紙上（real_run / dry_run）"))
    expected = report.get("expected") if "expected" in report else report.get("預期")
    actual = report.get("actual") if "actual" in report else report.get("交付")
    if not isinstance(expected, dict) or not expected or not isinstance(actual, dict):
        raise ValueError(_t(f"Back to the Maintainer: {case} has no expected fields or no delivered record (expected / actual)",
                            f"退回 Maintainer：{case} 缺少預期欄位或交付記錄"))
    differences = []
    for field, wanted in expected.items():
        if field not in actual:
            differences.append(_t(f"{field}: expected {json.dumps(wanted, ensure_ascii=False)}, missing from the delivery",
                                  f"{field}：預期 {json.dumps(wanted, ensure_ascii=False)}，交付缺少此欄"))
        elif json.dumps(wanted, sort_keys=True) != json.dumps(actual[field], sort_keys=True):
            differences.append(_t(
                f"{field}: expected {json.dumps(wanted, ensure_ascii=False)}, delivered {json.dumps(actual[field], ensure_ascii=False)}",
                f"{field}：預期 {json.dumps(wanted, ensure_ascii=False)}，交付 {json.dumps(actual[field], ensure_ascii=False)}"))
    if differences:
        raise ValueError(_t(f"Back to the Maintainer: {case} ({mode})\n", f"退回 Maintainer：{case}（{mode}）\n")
                         + "\n".join(differences))
    label = _t("real run passed" if mode in ("實跑", "real_run") else "dry-run only (pending real run)",
               "實跑符合" if mode in ("實跑", "real_run") else "僅紙上走過，待實跑")
    return _t(
        f"Acceptance {case} | {label} | checked: {', '.join(expected)}",
        f"產品案例 {case}｜{label}｜已對照 {'、'.join(expected)}",
    )


def check_prep(folder):
    """第 1 站檢查點（kai → Maintainer → Architect）：比對產品驗收.json 並驗施工準備。"""
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError(_t(f"Unit folder not found: {folder}", f"找不到單元資料夾：{folder}"))

    errors = []
    mode = parse_mode(folder)
    if mode["language"] not in set(VALID_LANGS.values()):
        errors.append(_t(
            f"mode.txt: invalid language {mode['language_raw']} (accepted: {' / '.join(sorted(set(VALID_LANGS.values())))})",
            f"模式.txt 語言不合法：{mode['language_raw']}（只收 {' / '.join(sorted(set(VALID_LANGS.values())))}）"))
    if mode["writer"] not in VALID_WRITERS:
        errors.append(_t(f"mode.txt: invalid writer {mode['writer']} (accepted: {sorted(VALID_WRITERS)})",
                         f"模式.txt 誰寫不合法：{mode['writer']}（只收 {sorted(VALID_WRITERS)}）"))

    words_path = zhiyi_paths.find_spec(folder)
    words_info = None
    if not words_path.is_file():
        errors.append(_t(f"Missing spec.md / 原話.md: {words_path}", f"缺少 spec.md / 原話.md：{words_path}"))
    else:
        wtext = words_path.read_text(encoding="utf-8")
        words_info = parse_words_md(wtext)
        errors.extend(words_info["errors"])
        if "外面/" in wtext and not any(neg in wtext for neg in ("無 外面/", "沒有 外面/", "不用 外面/", "無需 外面/")):
            ext_dir = zhiyi_paths.find_external_dir(folder)
            has_files = ext_dir.is_dir() and any(p.is_file() for p in ext_dir.rglob("*"))
            if not has_files:
                errors.append(_t("spec.md mentions \"外面/\", but the 外面/ folder is missing or has no real sample files",
                                 "原話.md 提到「外面/」，但 外面/ 資料夾不存在或裡面沒有真實樣本檔"))

    smap_path = find_structure_map(folder)
    smap_info = None
    if smap_path is None or not smap_path.is_file():
        errors.append(_t("Missing structure_map.md (the Maintainer writes the structure map first: put it in ../structure_map.md "
                         "or this folder, or name it in mode.txt with \"structure_map: <path>\")",
                         "缺少 結構圖.md（請 Maintainer 先完成 structure-map：放在 ../結構圖.md、本資料夾，或在 模式.txt 寫「結構圖：<路徑>」）"))
    else:
        try:
            product = product_result(smap_path)
        except ValueError as exc:
            errors.append(str(exc))
        smap_info = parse_structure_map(smap_path.read_text(encoding="utf-8"))
        errors.extend(smap_info["errors"])
        unit_names = [u["name"] for u in smap_info["units"]]
        if unit_names and folder.name not in unit_names:
            errors.append(_t(f"structure_map.md: the unit list in section 4 ({', '.join(unit_names)}) does not include this folder's name \"{folder.name}\"",
                             f"結構圖.md 第 4 段單元清單（{'、'.join(unit_names)}）未包含本資料夾名稱「{folder.name}」"))

    if errors:
        hdr = _t("check-prep FAILED (blocked before Architect):", "check-prep 未通過（擋在 Architect 開工前）：")
        raise ValueError(hdr + "\n- " + "\n- ".join(errors))

    return _t(
        f"PASS check-prep ({folder.name}: structure map, unit spec, dependencies & mode verified)\n"
        f"  {product}\n"
        f"  structure_map : {smap_path} ({len(smap_info['units'])} unit(s))\n"
        f"  requirements  : {len(words_info['requirements'])} | language: {mode['language']} | builder: {mode['writer']}\n"
        f"[MAINTAINER CHECK]: check-prep validates format ONLY, not intent. Before running Architect, confirm:\n"
        f"  1. spec.md states WHAT is needed + real language rules (NEVER copied legacy implementation steps).\n"
        f"  2. Human Owner approved any rewritten behavior or ambiguous edge cases.\n"
        f"Next: zhiyi architect {folder}",
        f"PASS check-prep（{folder.name} 施工準備：文件格式、單元依賴、模式與已宣告的樣本檔）\n"
        f"  {product}\n"
        f"  結構圖：{smap_path}（共 {len(smap_info['units'])} 支單元）\n"
        f"  原話要求：{len(words_info['requirements'])} 條｜語言：{mode['language']}｜寫手：{mode['writer']}\n"
        f"[MAINTAINER 檢查]：check-prep 只驗格式、不驗需求是否寫對。跑 Architect 前確認：\n"
        f"  1. 原話.md 只寫「需要什麼＋語言本身規則」（禁抄舊程式實作做法）。\n"
        f"  2. 改寫既有行為或模糊邊界已先給 Human Owner 確認。\n"
        f"下一步：zhiyi architect {folder}",
    )


def _strip_outer_paren_notes(s):
    """去掉反引號外層的補充括號說明（共用 Zhiyi 建置的 design_parser.strip_outer_paren_notes）。"""
    from zhiyi.pipeline import design_parser
    return design_parser.strip_outer_paren_notes(s)


def _extract_backticks(s):
    from zhiyi.pipeline import design_parser
    return design_parser.extract_backticks(s)

__all__ = ['CHEAT_LINE_RE', 'COMPARE_FILE', 'CORE_DIR', 'THIS_DIR', 'VALID_LANGS', 'VALID_WRITERS', '_extract_backticks', '_strip_outer_paren_notes', 'check_prep', 'find_structure_map', 'parse_mode', 'parse_structure_map', 'parse_words_md', 'product_result']
