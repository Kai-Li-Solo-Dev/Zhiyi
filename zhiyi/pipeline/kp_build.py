"""KP3/KP4：簡單分數事後對帳、needs-rebuild、失敗歸因與 check_ready_to_build。"""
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
from zhiyi.pipeline import function_list   # noqa: E402
from zhiyi.pipeline import passed_functions   # noqa: E402
from zhiyi import data_dir   # noqa: E402
from zhiyi.pipeline import exam   # noqa: E402
from zhiyi.metrics import complexity   # noqa: E402

COMPARE_FILE = "compare紀錄.json"
VALID_LANGS = {"python": "python", "py": "python", "rust": "rust", "c": "c"}
VALID_WRITERS = {"gemma4", "gemma4-e4b", "gemma4-base", "deepseek", "config"}
CHEAT_LINE_RE = re.compile(
    r"(?:at\s+most|under|max(?:imum)?|fewer\s+than|no\s+more\s+than|<=)\s*\d+\s*lines"
    r"|不超過\s*\d+\s*行|最多\s*\d+\s*行",
    re.IGNORECASE,
)


from zhiyi.pipeline.kp_prep import *  # noqa: F401,F403
from zhiyi.pipeline.kp_design import *  # noqa: F401,F403
from zhiyi.pipeline.kp_precheck import *  # noqa: F401,F403
from zhiyi.pipeline.kp_precheck import _METRIC_EN  # noqa: E402
from zhiyi.config import msg  # noqa: E402

def check_post_drift(folder):
    """第 4 站事後對帳：比對 Code Builder 寫完的實際簡單分數 vs Architect 的 compare紀錄.json，並檢查超線。
    回 {"over_limit": [...], "drift_warnings": [...], "lines": [...]}。
    """
    folder = Path(folder).expanduser().resolve()
    lang = parse_mode(folder)["language"]
    limit = _comfort_for_lang(lang)
    comp_path = folder / COMPARE_FILE
    comp_records = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.is_file() else {}

    excused = {}
    for ep in (folder.parent / "例外.txt", folder / "例外.txt"):
        if ep.is_file():
            for line in ep.read_text(encoding="utf-8").splitlines():
                if "：" in line and not line.startswith("#"):
                    k, v = line.split("：", 1)
                    excused[k.strip()] = v.strip()

    stages = data_dir.where() / "stages"
    runs_map = passed_functions.last_runs(folder, None)
    over_limit = []
    drift_warnings = []
    lines = []

    for fn_name, run_tag in runs_map.items():
        chain_board = stages / run_tag.rsplit("-", 1)[0] / "寫_chain.json"
        if chain_board.is_file() and not passed_functions.passed(run_tag):
            continue
        code_path = stages / run_tag / "寫_code.py"
        if not code_path.is_file():
            continue
        code = code_path.read_text(encoding="utf-8")
        if not code.strip():
            continue
        try:
            actual, _ = _measure_code_for_lang(code, lang, fn_name)
            if actual is None:
                actual, _ = _measure_code_for_lang(code, lang, None)
        except ValueError as exc:
            lines.append(msg(f"⚠ Cannot measure {fn_name} ({run_tag}): {exc}", f"⚠ 無法量測 {fn_name}（{run_tag}）：{exc}"))
            continue
        if actual is None:
            continue

        beyond = [msg(f"{_METRIC_EN.get(k, k)} {actual[k]} > {v}", f"{k} {actual[k]} > {v}")
                  for k, v in limit.items() if actual[k] > v]
        is_over = bool(beyond) and fn_name not in excused
        if is_over:
            over_limit.append((fn_name, msg(", ", "、").join(beyond)))

        if fn_name in comp_records:
            est = comp_records[fn_name]
            ep, ed, el = est.get("路數", 0), est.get("巢狀", 0), est.get("行數", 0)
            ap, ad, al = actual["路數"], actual["巢狀"], actual["行數"]
            dp, dd, dl = ap - ep, ad - ed, al - el
            diff_line = msg(
                f"[compare vs actual] {fn_name}: estimate({ep}/{ed}/{el}) -> actual({ap}/{ad}/{al}) | Δ({dp:+d}/{dd:+d}/{dl:+d})",
                f"[compare 對照] {fn_name}：預估({ep}/{ed}/{el}) → 實作({ap}/{ad}/{al})｜差值 Δ({dp:+d}/{dd:+d}/{dl:+d})",
            )
            lines.append(diff_line)
            big_jump = (
                is_over
                or (ap >= ep + 4 and ap >= max(1, ep) * 1.5)
                or (ad >= ed + 2)
                or (al >= el + 12 and al >= max(1, el) * 1.8)
            )
            if big_jump:
                warning = msg(
                    f"⚠ compare estimate drift: {fn_name} compare beforehand ({ep}/{ed}/{el}) vs actual ({ap}/{ad}/{al})"
                    + (f" [actual over the limits: {', '.join(beyond)}]" if is_over else "")
                    + " -> Human Owner and Maintainer: check whether the standard prompt failed to lock in the draft's "
                      "structure, or recalibrate compare",
                    f"⚠ compare 預估落差警告：{fn_name} 事前 compare({ep}/{ed}/{el}) vs 實作({ap}/{ad}/{al})"
                    + (f"［實作超線：{'、'.join(beyond)}］" if is_over else "")
                    + " → 請 Human Owner 與 Maintainer 檢視標準 Prompt 是否未鎖住草稿結構，或校準 compare",
                )
                drift_warnings.append((fn_name, warning))
                lines.append(warning)

    return {
        "over_limit": over_limit,
        "drift_warnings": drift_warnings,
        "lines": lines,
    }


def list_needs_rebuild(folder, only_fns=None):
    """增量建置判斷（KP3）：回傳真正需要寫碼／重寫的函式清單。
    只重建：未通過、超線、或自身 prompt/cases 確實變動的函式；不因文字提及上游函式名就盲目連鎖重寫未變動函式。"""
    folder = Path(folder).expanduser().resolve()
    from zhiyi import paths as zhiyi_paths
    parsed = parse_design_md(zhiyi_paths.find_design(folder).read_text(encoding="utf-8"), strict=False)
    all_fns = [f["name"] for f in parsed["functions"]]
    only_set = set(only_fns) if only_fns else None

    runs_map = passed_functions.last_runs(folder, None)
    drift = check_post_drift(folder)
    over_set = {n for n, _ in drift["over_limit"]}
    stages = data_dir.where() / "stages"

    todo = []
    for name in all_fns:
        if only_set is not None and name not in only_set:
            continue
        pfile = folder / f"prompt_{name}.txt"
        cur_prompt = pfile.read_text(encoding="utf-8") if pfile.is_file() else ""
        run_tag = runs_map.get(name)
        if not run_tag or not passed_functions.passed(run_tag) or name in over_set:
            todo.append(name)
            continue
        stage_prompt_file = stages / run_tag / "寫_prompt.txt"
        stage_cfg_file = stages / run_tag / "寫_設定.json"
        cfile = folder / f"cases_{name}.json"
        if not stage_prompt_file.is_file():
            todo.append(name)
            continue
        if cfile.is_file() and stage_cfg_file.is_file() and cfile.stat().st_mtime > stage_cfg_file.stat().st_mtime + 1.0:
            todo.append(name)
            continue
        prev_ns, _ = _parse_prompt_sections(stage_prompt_file.read_text(encoding="utf-8"))
        cur_ns, _ = _parse_prompt_sections(cur_prompt)
        if prev_ns.get("task") != cur_ns.get("task") or prev_ns.get("must_do") != cur_ns.get("must_do"):
            todo.append(name)
    return todo


def diagnose_failure(folder, failed_fns, drift_info=None):
    """Code Builder（最終試金石）未過或超線時，給出明確的退回路由診斷。"""
    folder = Path(folder).expanduser().resolve()
    if drift_info is None:
        drift_info = check_post_drift(folder)
    drift_names = {n for n, _ in drift_info["drift_warnings"]}
    out = [msg("== Code Builder checkpoint diagnosis (who the failure goes back to) ==",
               "== Code Builder 檢查點診斷（失敗歸因路由）==")]

    for fn_name, err in failed_fns:
        low_err = err.lower()
        if any(k in low_err for k in ("filenotfounderror", "no such file", "外面")):
            out.append(msg(
                f"- {fn_name} (external file / sample missing) -> back to the **Maintainer**: check the real samples "
                f"in `外面/` and the boundary conditions in `spec.md`",
                f"- {fn_name}（外部檔案／樣本缺失）→ 退回 **Maintainer**：檢查 `外面/` 真實樣本與 `原話.md` 邊界條件"))
        elif fn_name in drift_names:
            out.append(msg(
                f"- {fn_name} (compare estimated it low, but the code failed) -> escalate to the **Maintainer + Human Owner**: "
                f"check the standard prompt and compare's blind spot",
                f"- {fn_name}（compare 預估低但實作失敗）→ 升級 **Maintainer ＋ Human Owner**：檢視標準 Prompt 與 compare 盲點"))
        else:
            out.append(msg(
                f"- {fn_name} (still fails its cases after self-repair) -> back to the **Architect**: the data representation "
                f"or must_do is not simple enough; change the representation and test again (do not change the function list)",
                f"- {fn_name}（自修後仍未通過假例子）→ 退回 **Architect**：資料表示法或 must_do 不夠單純，換表示法重測（不准改函式清單）"))

    for fn_name, beyond_txt in drift_info["over_limit"]:
        if fn_name in drift_names:
            out.append(msg(
                f"- {fn_name} (simplicity score over the limits: {beyond_txt}, and far from the compare estimate) -> "
                f"warn the **Human Owner + Maintainer** and send it back to the **Architect** to redo the representation",
                f"- {fn_name}（簡單分數超線：{beyond_txt}，且與 compare 預估落差大）→ 警告 **Human Owner ＋ Maintainer** 並退回 **Architect** 重設表示法",
            ))
        else:
            out.append(msg(
                f"- {fn_name} (simplicity score over the limits: {beyond_txt}) -> back to the **Architect**: use a more basic "
                f"data representation to simplify the control flow (the Law: do not split the function)",
                f"- {fn_name}（簡單分數超線：{beyond_txt}）→ 退回 **Architect**：換更基本的資料表示法簡化控制流（法：不准拆函式）",
            ))

    if drift_info["over_limit"]:
        fns_csv = ",".join(fn for fn, _ in drift_info["over_limit"])
        facts = "; ".join(f"{fn} ({beyond})" for fn, beyond in drift_info["over_limit"])
        out.append(
            f'Next: zhiyi architect {folder} --only {fns_csv} "Complexity over limit: {facts}. Simplify data representation and control flow without changing the function list."'
        )

    return "\n".join(out)


def check_single_send(prompt_path, cases_path):
    """封住單函式旁門（`harness send` / `送.sh`）：任何單函式送寫碼前，同樣強制驗過 check_prep、法、該函式 compare 門檻、Prompt 禁詞與假例子題數。"""
    pfile = Path(prompt_path).expanduser().resolve()
    cfile = Path(cases_path).expanduser().resolve()
    folder = cfile.parent
    legacy = _is_legacy_pre_kp_unit(folder)
    if not legacy:
        check_prep(folder)

    if not pfile.is_file() or not cfile.is_file():
        raise ValueError(msg(f"Prompt or cases file not found: {pfile} / {cfile}", f"找不到 prompt 或 cases 檔：{pfile} / {cfile}"))
    cdata = json.loads(cfile.read_text(encoding="utf-8"))
    fn_name = cdata.get("函式", "")
    if not fn_name:
        raise ValueError(msg(f"{cfile.name} has no \"函式\" field", f"{cfile.name} 缺少「函式」欄位"))

    from zhiyi import paths as zhiyi_paths
    design_path = zhiyi_paths.find_design(folder)
    if not design_path.is_file():
        raise ValueError(msg(f"Missing {design_path}", f"缺少 {design_path}"))
    parsed = parse_design_md(design_path.read_text(encoding="utf-8"), strict=not legacy)
    if parsed["errors"]:
        raise ValueError(msg("design.md is not in the right format:\n- ", "設計.md 格式未過：\n- ") + "\n- ".join(parsed["errors"]))
    fn_map = {f["name"]: f for f in parsed["functions"]}
    if fn_name not in fn_map:
        raise ValueError(msg(f"Function {fn_name} is not in design.md", f"函式 {fn_name} 不在 設計.md 裡"))

    pns, perrs = _parse_prompt_sections(pfile.read_text(encoding="utf-8"))
    if perrs:
        raise ValueError(msg(f"{pfile.name} fails the standard prompt check:\n- ", f"{pfile.name} 未過標準 Prompt 檢查：\n- ")
                         + "\n- ".join(perrs))

    if not legacy:
        limit = _comfort_for_lang(parse_mode(folder)["language"])
        comp_path = folder / COMPARE_FILE
        comp_records = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.is_file() else {}
        if fn_name in comp_records:
            crec = comp_records[fn_name]
            over = [(k, crec[k], v) for k, v in limit.items() if crec.get(k, 0) > v]
            if over:
                raise ValueError(msg(
                    f"The compare record of function {fn_name} is over the limits "
                    f"({', '.join(f'{_METRIC_EN.get(k, k)} {n} > {v}' for k, n, v in over)}); it cannot be sent",
                    f"函式 {fn_name} 的 compare 紀錄超線（{'、'.join(f'{k} {n} > {v}' for k, n, v in over)}），禁止送出",
                ))

        cases = cdata.get("題")
        if not isinstance(cases, list) or len(cases) < 2:
            raise ValueError(msg(f"{cfile.name} needs at least 2 cases", f"{cfile.name} 至少要有 2 題假例子"))

    return msg(f"PASS check-send ({fn_name})", f"PASS check-send（{fn_name}）")


def check_ready_to_build(folder):
    """第 4 站組裝前門檻（擋住 `harness build` 旁門）：確認所有鎖定函式已過、無未豁免的簡單分數超線、無設計改後未重送。"""
    folder = Path(folder).expanduser().resolve()
    is_engine = (folder / "型別.rs").exists() and not (folder / "場.jsonl").exists() and any(
        (d / "場.jsonl").exists() for d in folder.iterdir() if d.is_dir()
    )
    targets = (
        [d for d in sorted(folder.iterdir()) if d.is_dir() and (d / "場.jsonl").exists()]
        if is_engine
        else [folder]
    )
    errors = []
    for one in targets:
        rec = function_list.record_of(one)
        runs_map = passed_functions.last_runs(one, None)
        if rec is not None:
            for fn_name in rec["函式"]:
                if fn_name not in runs_map:
                    errors.append(msg(f"[{one.name}] function {fn_name} has not been written and passed yet",
                                      f"[{one.name}] 函式 {fn_name} 尚未送寫碼通過"))
                elif not passed_functions.passed(runs_map[fn_name]):
                    errors.append(msg(f"[{one.name}] function {fn_name} did not pass all its cases in its last run ({runs_map[fn_name]})",
                                      f"[{one.name}] 函式 {fn_name} 最後一場（{runs_map[fn_name]}）假例子未全過"))
        drift = check_post_drift(one)
        for fn_name, beyond_txt in drift["over_limit"]:
            errors.append(msg(f"[{one.name}] function {fn_name} is over the simplicity score limits ({beyond_txt}); "
                              f"the product cannot be assembled until it passes",
                              f"[{one.name}] 函式 {fn_name} 簡單分數超線（{beyond_txt}），未通過報告禁止組裝成品"))

        sent_file = one / "設計_送出時.json"
        from zhiyi import paths as zhiyi_paths
        design_file = zhiyi_paths.find_design(one)
        if sent_file.is_file() and design_file.is_file():
            sent_map = json.loads(sent_file.read_text(encoding="utf-8"))
            cur_map = {
                f["name"]: f["raw_section"]
                for f in parse_design_md(design_file.read_text(encoding="utf-8"), strict=False)["functions"]
            }
            for fn_name in runs_map:
                if fn_name in sent_map and fn_name in cur_map and sent_map[fn_name] != cur_map[fn_name]:
                    errors.append(msg(f"[{one.name}] function {fn_name} changed in design.md but has not been written again",
                                      f"[{one.name}] 函式 {fn_name} 在 設計.md 已改動但尚未重送寫碼"))

    if errors:
        raise ValueError(msg("check-build FAILED (a product that does not meet the bar cannot be assembled):\n- ",
                             "check-build 未通過（禁止組裝未達標成品）：\n- ") + "\n- ".join(errors))
    return msg(f"PASS check-build ({folder.name})", f"PASS check-build（{folder.name}）")

__all__ = ['CHEAT_LINE_RE', 'COMPARE_FILE', 'CORE_DIR', 'THIS_DIR', 'VALID_LANGS', 'VALID_WRITERS', 'check_post_drift', 'check_ready_to_build', 'check_single_send', 'diagnose_failure', 'list_needs_rebuild']
