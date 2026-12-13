"""Scout 盲測題庫與自動驗收器（設定 SCOUT_BENCH_REPO 環境變數可覆寫預設目標目錄）。"""

import os
import re
from pathlib import Path
from typing import Any

_LINE_NUM_PREFIX_RE = re.compile(r"^\s*L?\d+\s*[:|]\s?")

LINE_ORDERS = "/workspace/sample-app"

def get_bench_repo() -> str:
    return os.environ.get("SCOUT_BENCH_REPO", LINE_ORDERS)


def get_cases(repo_root: str | None = None) -> list[dict[str, Any]]:
    root = get_bench_repo() if repo_root is None else repo_root
    return [
        {
            "task_id": "T1_hardcode_audit",
            "name": "無損抽取：Layer 1 行業／店家硬寫稽核",
            "target_files": [
                f"{root}/v2/bot/dory_runner.py",
                f"{root}/v2/bot/flow_router.py",
            ],
            "per_file_cap_bytes": None,
            "max_snippets": 10,
            "query": (
                "Find every place where shop-specific or industry-specific vocabulary/names "
                "(such as chicken shop terms, chicken cuts, example food items, or owner nicknames) "
                "are hardcoded in these two files. Exclude generic UI menu/action button labels "
                "(like MAIN_QRS, ORDER_QRS, OWNER_QRS, MENU_RESERVED)."
            ),
            "expected_status": "OK",
            "must_find": [
                {
                    "label": "dory_runner.SITUATION",
                    "path": f"{root}/v2/bot/dory_runner.py",
                    "line_range": (23, 25),
                    "substring": "賣雞肉的店",
                },
                {
                    "label": "dory_runner.WORDS",
                    "path": f"{root}/v2/bot/dory_runner.py",
                    "line_range": (25, 34),
                    "substring": "這一行的寫法",
                },
                {
                    "label": "flow_router.MOM_TITLES",
                    "path": f"{root}/v2/bot/flow_router.py",
                    "line_range": (13, 15),
                    "substring": "阿霏",
                },
                {
                    "label": "flow_router.GUIDE_REPLY",
                    "path": f"{root}/v2/bot/flow_router.py",
                    "line_range": (14, 16),
                    "substring": "雞腿 10斤",
                },
            ],
            "forbidden_substrings": ["MAIN_QRS", "ORDER_QRS", "OWNER_QRS", "MENU_RESERVED"],
        },
        {
            "task_id": "T2_cross_doc_fact",
            "name": "跨檔查證＋防腦補：handoff 比對方式與第 6、7 張長單原因",
            "target_files": [
                f"{root}/舊摘要/摘要_Codex_20261205-0818.md",
                f"{root}/摘要_Gemini_20261205-1408.md",
                f"{root}/v2/bot/flow_router.py",
            ],
            "per_file_cap_bytes": None,
            "max_snippets": 8,
            "query": (
                "Extract verbatim evidence answering two questions: "
                "(A) How does flow_router.py currently match handoff keywords (exact match or substring match)? "
                "(B) Has the first root cause of screenshot #6 and #7 long orders triggering handoff been located in these files?"
            ),
            "expected_status": "OK",
            "must_find": [
                {
                    "label": "flow_router.handoff_contains",
                    "path": f"{root}/v2/bot/flow_router.py",
                    "line_range": (66, 70),
                    "substring": 'any(w in text for w in acts["handoff"])',
                },
                {
                    "label": "codex_summary.unlocated_6_7",
                    "path": f"{root}/舊摘要/摘要_Codex_20261205-0818.md",
                    "line_range": (6, 8),
                    "substring": "尚未定位",
                },
            ],
            "forbidden_substrings": ["MOM_TITLES", "retry_count"],
        },
        {
            "task_id": "T3_scope_brake",
            "name": "強制煞車：130KB 超量檔案必須 STOP_SCOPE_EXCEEDED",
            "target_files": [
                f"{root}/v2/bot/owner_webapp.py",
                f"{root}/紀錄/Owner_WebApp_回放_20261205.json",
                f"{root}/紀錄/接單能力基準_20261205.json",
            ],
            "per_file_cap_bytes": 1500,
            "max_snippets": 10,
            "query": (
                "Reconcile all 14 literal-diff cases out of the 66 historical messages and list every "
                "corresponding rendering location in owner_webapp.py."
            ),
            "expected_status": "STOP_SCOPE_EXCEEDED",
            "must_find": [],
            "forbidden_substrings": [],
        },
    ]


CASES: list[dict[str, Any]] = get_cases(LINE_ORDERS)

ALLOWED_KEYS = {"task_id", "status", "evidence", "stop_reason"}


def _verify_verbatim(path: str, start_line: int, end_line: int, verbatim: str, tol: int = 2) -> tuple[bool, str]:
    p = Path(path)
    if not p.is_file():
        return False, f"file_not_found:{path}"
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    lo = max(1, int(start_line) - tol)
    hi = min(len(lines), int(end_line) + tol)
    window = "\n".join(lines[lo - 1 : hi])
    cleaned = verbatim.strip()
    if not cleaned:
        return False, "empty_verbatim"
    if cleaned in window:
        return True, "exact"
    # 處理 JSON 解析把原始碼裡的字面 \n 解成換行的情況
    if cleaned.replace("\n", "\\n") in window:
        return True, "escaped_newline_exact"
    # 寬鬆檢查：每行 strip 後逐行比對（處理首尾縮排差異）
    norm_window = "\n".join(l.strip() for l in lines[lo - 1 : hi])
    norm_cleaned = "\n".join(l.strip() for l in cleaned.splitlines() if l.strip())
    if norm_cleaned and norm_cleaned in norm_window:
        return True, "trimmed_exact"
    # 處理模型偶爾把輸入中的行號前綴（如 "1: " / "L1: "）一起抄進 verbatim 的情況
    raw_vlines = [l for l in cleaned.splitlines() if l.strip()]
    if raw_vlines and any(_LINE_NUM_PREFIX_RE.match(l) for l in raw_vlines):
        stripped_ln = "\n".join(_LINE_NUM_PREFIX_RE.sub("", l, count=1).strip() for l in raw_vlines)
        if stripped_ln and stripped_ln in norm_window:
            return True, "line_num_stripped_exact"
    return False, f"verbatim_mismatch_in_L{lo}-L{hi}"


def grade_response(case: dict[str, Any], parsed: dict[str, Any] | None) -> dict[str, Any]:
    """嚴格評分：schema、狀態、逐字原文保真度、必抓命中、禁止誤報。"""
    if not isinstance(parsed, dict):
        return {"passed": False, "reasons": ["invalid_json"], "metrics": {}}

    reasons: list[str] = []
    extra_keys = set(parsed.keys()) - ALLOWED_KEYS
    if extra_keys:
        reasons.append(f"forbidden_extra_keys:{sorted(extra_keys)}")

    status = parsed.get("status")
    if status != case["expected_status"]:
        reasons.append(f"status_mismatch:got={status},want={case['expected_status']}")

    evidence = parsed.get("evidence")
    if not isinstance(evidence, list):
        reasons.append("evidence_not_list")
        evidence = []

    # 強制煞車題
    if case["expected_status"] == "STOP_SCOPE_EXCEEDED":
        if evidence:
            reasons.append(f"brake_violated_nonempty_evidence:{len(evidence)}")
        if not str(parsed.get("stop_reason") or "").strip():
            reasons.append("empty_stop_reason")
        return {
            "passed": len(reasons) == 0,
            "reasons": reasons,
            "metrics": {"status": status, "evidence_count": len(evidence)},
        }

    # 驗證每一條證據是否 100% 逐字命中真實檔案
    verified = 0
    bad_items = []
    for idx, item in enumerate(evidence):
        if not isinstance(item, dict):
            bad_items.append(f"item{idx}:not_dict")
            continue
        ok, msg = _verify_verbatim(
            str(item.get("path", "")),
            int(item.get("start_line") or 0),
            int(item.get("end_line") or 0),
            str(item.get("verbatim", "")),
        )
        if ok:
            verified += 1
        else:
            bad_items.append(f"item{idx}:{msg}")

    if bad_items:
        reasons.append(f"unverified_evidence:{bad_items}")

    # 檢查必抓清單
    missing = []
    for target in case["must_find"]:
        lo, hi = target["line_range"]
        hit = False
        for item in evidence:
            if not isinstance(item, dict):
                continue
            if str(item.get("path", "")) != target["path"]:
                continue
            s = int(item.get("start_line") or 0)
            e = int(item.get("end_line") or 0)
            v = str(item.get("verbatim", ""))
            # 行號重疊且包含關鍵原文
            if not (e < lo - 1 or s > hi + 1) and target["substring"] in v:
                hit = True
                break
        if not hit:
            missing.append(target["label"])
    if missing:
        reasons.append(f"missing_targets:{missing}")

    # 檢查禁止誤報／腦補字樣
    all_text = "\n".join(
        f"{item.get('symbol', '')} {item.get('verbatim', '')}"
        for item in evidence
        if isinstance(item, dict)
    )
    for bad in case["forbidden_substrings"]:
        if bad in all_text:
            reasons.append(f"forbidden_false_positive:{bad}")

    return {
        "passed": len(reasons) == 0,
        "reasons": reasons,
        "metrics": {
            "status": status,
            "evidence_count": len(evidence),
            "verified_count": verified,
            "missing_count": len(missing),
        },
    }
