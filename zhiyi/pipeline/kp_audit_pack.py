import re


def build_audit_messages(unit_name, structure_md, words_md, design_md, reqs=None, cases_summary="", lang="zh-TW"):
    use_en = str(lang or "").strip().lower().startswith("en")
    req_rule = ""
    req_block = ""
    if reqs:
        req_ids_str = ", ".join(f"REQ-{rid}" for rid, _ in reqs)
        req_lines = [f"- REQ-{rid}: {rtxt}" for rid, rtxt in reqs]
        if use_en:
            req_rule = (
                f"\n5. Requirement-by-Requirement Audit (MANDATORY): First list one line per requirement for ALL of {req_ids_str}, formatted as:\n"
                "   `REQ-<id>: PASS - <brief evidence>` or `REQ-<id>: FLAG [AUTO_FIX|HUMAN_DECISION] - <exact missing/violated clause, loop/condition/delegation in design.md or cases>`.\n"
                "   Use `[HUMAN_DECISION]` when the spec itself has a contradiction, ambiguity, or scope/policy decision that requires the Human Owner; use `[AUTO_FIX]` when it is a mechanical omission in design.md or cases_*.json.\n"
                "   Check especially whether every 'until', 'if', cross-function delegation, rounding, and boundary rule is explicitly in design.md AND tested in cases.\n"
                "   Any vague FLAG without citing a concrete `REQ-<id>` is invalid."
            )
            req_block = "\n\n## Numbered Requirements (Audit Every Item)\n" + "\n".join(req_lines)
        else:
            req_rule = (
                f"\n5. 逐條需求覆核（必做）：你必須先逐條列出 {req_ids_str} 的比對結果，每條獨立一行，格式為：\n"
                "   `REQ-<id>: PASS - <簡短證據>` 或 `REQ-<id>: FLAG [AUTO_FIX|HUMAN_DECISION] - <指出 design.md 或 cases 漏掉/違反的具體條文、迴圈/條件/呼叫委派>`。\n"
                "   規格本身矛盾／模糊／需人類拍板範圍時標 `[HUMAN_DECISION]`；單純設計或測資漏寫時標 `[AUTO_FIX]`。\n"
                "   特別檢查「直到 / until」、「如果 / if」、「呼叫某函式 / reuse」、「四捨五入 / 邊界」是否真的寫進 design.md 的 `- 要做的事：` 且在 cases 中有題測到。\n"
                "   任何沒有引用具體 `REQ-<id>` 編號的空泛 FLAG 均視為無效審查。"
            )
            req_block = "\n\n## 編號需求清單（必逐條核對）\n" + "\n".join(req_lines)

    if use_en:
        system_prompt = (
            "You are a read-only cold auditor. You do NOT write code, modify files, or invent requirements.\n"
            "Compare the provided documents strictly to find inconsistencies and risks.\n"
            "Check each dimension in order:\n"
            "0. Spec Self-Contradictions & Precision Traps (MANDATORY): First inspect spec.md for internal contradictions, float-precision traps (e.g. demanding exact integers while giving a float formula like `ceil(pct / 100 * n)`), or undefined tie-breaking/boundary rules. When `## 0. Usage` is present in structure_map.md, judge boundary questions against it first; NEVER re-flag cases already listed in `## 3a. Deliberately accepted` or `Out of scope`. If a real contradiction or unratified boundary gap is found, flag with `[HUMAN_DECISION]` and output `VERDICT: FLAG`.\n"
            "1. Field / Naming / Spec Drift\n"
            "2. Redundancy or Over-Engineering\n"
            "3. Business Logic / Mutual-Exclusion Bugs (especially loop termination, cross-function reuse, rounding rules)\n"
            "4. Missing Critical Edge-Case Tests (verify every validation rule, boundary value, and error branch has a corresponding test case)\n"
            "   Note: for TypeScript units, expected values may use `{\"性質\": [[path, op, operand], ...]}` (property checks: dot path with `*` for every array element, op in `== != < <= > >= len`, operand is a JSON value or `{\"參數\": \"<idx>[.path]\"}`) when exact values cannot be hand-computed (floats, trig, PRNG). Treat this format as valid and audit whether the properties actually enforce the spec."
            + req_rule
            + "\nEnd with a standalone final line: `VERDICT: PASS` or `VERDICT: FLAG`."
        )
        cases_block = f"\n\n## Test Cases Summary\n{cases_summary.strip()}" if cases_summary and cases_summary.strip() else ""
        user_prompt = (
            "Unit: " + unit_name
            + "\n\n## structure_map.md\n" + structure_md.strip()
            + "\n\n## spec.md\n" + words_md.strip()
            + req_block
            + "\n\n## design.md\n" + design_md.strip()
            + cases_block
        )
    else:
        system_prompt = (
            "你是一名只讀冷血審查員。你不寫程式碼、不改任何檔案、不發明新需求。\n"
            "你只根據給定文件做跨文件比對，找出不一致與風險。\n"
            "請針對以下維度逐一比對：\n"
            "0. 規格自身矛盾與陷阱（必查）：先獨立檢視 原話.md/spec.md 本身是否有前後矛盾、浮點精度陷阱（例如同時要求精確整數又給 `ceil(pct / 100 * n)` 這類浮點公式）、或未定義清楚的邊界／平手規則。若結構圖有 `## 0. Usage`，請先依 Usage 判斷邊界是否真的重要；凡已列在 `## 3a. Deliberately accepted` 或 `Out of scope` 的項目**不可重複 FLAG**。若發現真實矛盾或未拍板邊界，必須立刻指出並標 `[HUMAN_DECISION]`、輸出 VERDICT: FLAG 退回 Human Owner 拍板，不可盲從照抄。\n"
            "1. 欄位／命名／規格漂移\n"
            "2. 冗餘或過度設計\n"
            "3. 商業邏輯／互斥漏洞（特別注意迴圈終止條件、跨函式重用一致性、四捨五入規則）\n"
            "4. 現場關鍵反例缺口（檢查每條驗證規則、每個邊界值與錯誤分支是否都有對應測資）\n"
            "   註：TypeScript 單元若預期值無法手算精確值（浮點數、三角函數、PRNG），合法支援 `{\"性質\": [[路徑, 運算, 對象], ...]}`（路徑以 `.` 分段、`*` 代表陣列每個元素，運算為 `== != < <= > >= len`，對象為 JSON 值或 `{\"參數\": \"<索引>[.路徑]\"}`）。請將此格式視為合法，專注審查這些性質是否真的覆蓋規格要求。"
            + req_rule
            + "\n最後必須獨立一行輸出 VERDICT: PASS 或 VERDICT: FLAG。"
        )
        cases_block = f"\n\n## cases 摘要\n{cases_summary.strip()}" if cases_summary and cases_summary.strip() else ""
        user_prompt = (
            "單元：" + unit_name
            + "\n\n## 結構圖.md\n" + structure_md.strip()
            + "\n\n## 原話.md\n" + words_md.strip()
            + req_block
            + "\n\n## 設計.md\n" + design_md.strip()
            + cases_block
        )
    return (system_prompt, user_prompt)


def parse_audit_verdict(raw_text, req_ids=None):
    report = raw_text.strip()
    matches = re.findall(r"(?im)^\s*(?:#+\s*)?(?:\*\*)?VERDICT\s*:\s*(PASS|FLAG)(?:\*\*)?\s*$", raw_text)
    if matches:
        verdict = matches[-1].upper()
    else:
        verdict = "FLAG"

    missing_reqs = []
    flagged_reqs = []
    human_decision_reqs = []
    auto_fix_reqs = []
    invalid_flag = False

    if req_ids:
        norm_ids = [str(int(str(r))) for r in req_ids]
        cited_any = False
        for rid in norm_ids:
            pat = re.compile(
                rf"(?im)^\s*(?:[-*]\s*|\d+[.、]\s*)?(?:\*\*)?REQ-?0*{re.escape(rid)}\b(?:\*\*)?\s*[:：]\s*(?:\*\*)?(PASS|FLAG|FAIL|MISSING)\b(.*)$"
            )
            m = pat.search(raw_text)
            if m:
                cited_any = True
                if m.group(1).upper() != "PASS":
                    flagged_reqs.append(rid)
                    tail = (m.group(2) or "").upper()
                    if "HUMAN_DECISION" in tail:
                        human_decision_reqs.append(rid)
                    elif "AUTO_FIX" in tail:
                        auto_fix_reqs.append(rid)
            else:
                if re.search(rf"(?i)\bREQ-?0*{re.escape(rid)}\b", raw_text):
                    cited_any = True
                else:
                    missing_reqs.append(rid)

        raw_verdict = verdict
        if flagged_reqs:
            verdict = "FLAG"
        elif verdict == "PASS" and missing_reqs:
            verdict = "FLAG"
        if raw_verdict == "FLAG" and not cited_any:
            invalid_flag = True

    return {
        "verdict": verdict,
        "ok": verdict == "PASS",
        "report": report,
        "missing_reqs": missing_reqs,
        "flagged_reqs": flagged_reqs,
        "human_decision_reqs": human_decision_reqs,
        "auto_fix_reqs": auto_fix_reqs,
        "invalid_flag": invalid_flag,
    }


def format_audit_summary(unit_name, verdict_obj, elapsed_s, unit_path=None, lang="zh-TW"):
    use_en = str(lang or "").strip().lower().startswith("en")
    first = f"[{verdict_obj['verdict']}] kp-audit {unit_name} ({elapsed_s:.1f}s)"
    notes = []
    if verdict_obj.get("invalid_flag"):
        notes.append("WARNING: Auditor emitted FLAG without citing any concrete REQ-<id>.")
    if verdict_obj.get("missing_reqs"):
        notes.append("WARNING: Auditor did not explicitly audit: " + ", ".join(f"REQ-{r}" for r in verdict_obj["missing_reqs"]))
    if verdict_obj.get("flagged_reqs"):
        notes.append("Flagged requirements: " + ", ".join(f"REQ-{r}" for r in verdict_obj["flagged_reqs"]))
    if verdict_obj.get("human_decision_reqs"):
        notes.append("Requires Human Owner decision: " + ", ".join(f"REQ-{r}" for r in verdict_obj["human_decision_reqs"]))
    if verdict_obj.get("auto_fix_reqs"):
        notes.append("Mechanical fix candidates (AUTO_FIX): " + ", ".join(f"REQ-{r}" for r in verdict_obj["auto_fix_reqs"]))
    header = first + ("\n" + "\n".join(notes) if notes else "")
    body = header + ("\n\n" + verdict_obj["report"] if verdict_obj.get("report") else "")
    target = unit_path or f"units/{unit_name}"
    if verdict_obj.get("verdict") == "FLAG":
        if use_en:
            body += (
                "\n\n---\nNext steps (FLAG = stop; max 2 automatic retries before escalating to Human Owner):\n"
                f"1. If `[HUMAN_DECISION]` or spec ambiguity/scope change: ask Human Owner first before editing spec.md.\n"
                f"2. To partially re-design affected function(s): `zhiyi architect {target} --only <fn1,fn2> \"fix reason\"`\n"
                f"3. Re-run cold audit until PASS: `zhiyi audit {target}`"
            )
        else:
            body += (
                "\n\n---\n下一步（FLAG 即停；最多自動重試 2 次，超過須回報 Human Owner）：\n"
                f"1. 若標示 `[HUMAN_DECISION]` 或涉及規格矛盾／範圍拍板：先向 Human Owner 確認，再改 spec.md / 原話.md。\n"
                f"2. 局部重設計受影響函式：`zhiyi architect {target} --only <fn1,fn2> \"修正說明\"`\n"
                f"3. 重跑冷血審查直到 PASS：`zhiyi audit {target}`"
            )
    elif verdict_obj.get("verdict") == "PASS":
        if use_en:
            body += (
                f"\n\n---\nNext: `zhiyi build-unit {target}`\n"
                "[MAINTAINER CHECK]: NEVER hand-write unit core code — run `build-unit` so the blind Code Builder + AST simplicity gate prove every function."
            )
        else:
            body += (
                f"\n\n---\n下一步：`zhiyi build-unit {target}`\n"
                "[MAINTAINER 檢查]：禁止手寫單元核心程式——必須跑 `build-unit`，讓盲工人與 AST 複雜度門禁逐一驗證。"
            )
    return body
