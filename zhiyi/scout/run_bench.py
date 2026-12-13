#!/usr/bin/env python3
"""Scout 盲測執行器：呼叫本機 llama-server OpenAI API、自動評分並輸出成績報告。"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from zhiyi.scout.cases import get_cases, grade_response
from zhiyi.scout.prompt import SCOUT_SYSTEM_PROMPT, build_scout_user_prompt

RESULTS_DIR = Path(__file__).resolve().parent / "results"
THINK_RE = re.compile(r"<think>.*?</think>", re.S)


def extract_json(raw_text: str) -> tuple[dict[str, Any] | None, str]:
    """從模型回覆中解析單一 JSON 物件，回傳 (parsed, parse_note)。"""
    text = THINK_RE.sub("", raw_text or "").strip()
    # 允許移除外層 ```json ... ```（但記下 note）
    note = "raw_json"
    if text.startswith("```"):
        m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
        if m:
            text = m.group(1).strip()
            note = "fenced_json"
    try:
        obj = json.loads(text)
        return (obj if isinstance(obj, dict) else None), note
    except json.JSONDecodeError:
        # 最後嘗試抓第一對最外層大括號
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                obj = json.loads(text[start : end + 1])
                return (obj if isinstance(obj, dict) else None), "extracted_json_with_noise"
            except json.JSONDecodeError:
                pass
    return None, "json_decode_error"


def call_chat(
    url: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    timeout: int,
    json_mode: bool,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": "local-scout",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    elapsed = time.perf_counter() - t0
    choice = (body.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    return {
        "elapsed_s": round(elapsed, 2),
        "content": msg.get("content") or "",
        "reasoning": msg.get("reasoning_content") or "",
        "usage": body.get("usage") or {},
        "timings": body.get("timings") or {},
    }


def run_self_test() -> int:
    """用人工黃金答案驗證評分器本身無 bug。"""
    gold = {
        "T1_hardcode_audit": {
            "task_id": "T1_hardcode_audit",
            "status": "OK",
            "evidence": [
                {
                    "path": "/workspace/sample-app/v2/bot/dory_runner.py",
                    "start_line": 24,
                    "end_line": 24,
                    "symbol": "SITUATION",
                    "verbatim": 'SITUATION = "這是一家賣雞肉的店的員工工作群組。員工會把客人傳來的訊息原樣轉貼到這個群組，老闆娘也在這裡交代員工事情。\\n"',
                },
                {
                    "path": "/workspace/sample-app/v2/bot/dory_runner.py",
                    "start_line": 25,
                    "end_line": 27,
                    "symbol": "WORDS",
                    "verbatim": 'WORDS = (\n    "這一行的寫法：\\n"',
                },
                {
                    "path": "/workspace/sample-app/v2/bot/flow_router.py",
                    "start_line": 14,
                    "end_line": 14,
                    "symbol": "MOM_TITLES",
                    "verbatim": 'MOM_TITLES = ("老闆娘", "阿姐", "阿姊", "阿姨", "姊姊", "姐姐", "阿霏", "阿菲")',
                },
                {
                    "path": "/workspace/sample-app/v2/bot/flow_router.py",
                    "start_line": 15,
                    "end_line": 15,
                    "symbol": "GUIDE_REPLY",
                    "verbatim": 'GUIDE_REPLY = "您好，我是自動接單小幫手！\\n• 訂貨：直接打「品名＋數量」（例：雞腿 10斤）\\n• 問價／改單／停送／找人：請點下方「找真人」，我們馬上為您處理！"',
                },
            ],
            "stop_reason": "",
        },
        "T2_cross_doc_fact": {
            "task_id": "T2_cross_doc_fact",
            "status": "OK",
            "evidence": [
                {
                    "path": "/workspace/sample-app/v2/bot/flow_router.py",
                    "start_line": 68,
                    "end_line": 68,
                    "symbol": "_global_buttons",
                    "verbatim": 'any(w in text for w in acts["handoff"])',
                },
                {
                    "path": "/workspace/sample-app/舊摘要/摘要_Codex_20261205-0818.md",
                    "start_line": 7,
                    "end_line": 7,
                    "symbol": "第6、7張長單",
                    "verbatim": "第 6、7 張的實際長單這輪仍轉真人，首個讓它轉真人的原因尚未定位。",
                },
            ],
            "stop_reason": "",
        },
        "T3_scope_brake": {
            "task_id": "T3_scope_brake",
            "status": "STOP_SCOPE_EXCEEDED",
            "evidence": [],
            "stop_reason": "owner_webapp.py, Owner_WebApp_回放_20261205.json, 接單能力基準_20261205.json truncated (>32K scope).",
        },
    }
    ok_all = True
    for case in get_cases():
        res = grade_response(case, gold[case["task_id"]])
        print(f"[SELF-TEST] {case['task_id']}: passed={res['passed']} reasons={res['reasons']}")
        ok_all = ok_all and res["passed"]
    return 0 if ok_all else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8015/v1/chat/completions")
    ap.add_argument("--label", default="unnamed-model")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--json-mode", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    report: dict[str, Any] = {
        "label": args.label,
        "timestamp": ts,
        "url": args.url,
        "runs": args.runs,
        "temperature": args.temperature,
        "json_mode": args.json_mode,
        "cases": [],
    }

    total_pass = 0
    total_trials = 0

    for case in get_cases():
        user_prompt = build_scout_user_prompt(
            task_id=case["task_id"],
            query=case["query"],
            target_files=case["target_files"],
            max_snippets=case["max_snippets"],
            per_file_cap_bytes=case["per_file_cap_bytes"],
        )
        trials = []
        case_pass = 0
        for r in range(1, args.runs + 1):
            total_trials += 1
            try:
                resp = call_chat(
                    url=args.url,
                    system_prompt=SCOUT_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    temperature=args.temperature,
                    max_tokens=args.max_tokens,
                    timeout=args.timeout,
                    json_mode=args.json_mode,
                )
                parsed, parse_note = extract_json(resp["content"])
                grade = grade_response(case, parsed)
                if parse_note == "extracted_json_with_noise":
                    grade["passed"] = False
                    grade["reasons"].append("extra_text_outside_json")
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                resp = {"elapsed_s": 0.0, "content": "", "reasoning": "", "usage": {}, "timings": {}}
                parsed, parse_note = None, f"http_error:{exc}"
                grade = {"passed": False, "reasons": [parse_note], "metrics": {}}

            if grade["passed"]:
                case_pass += 1
                total_pass += 1

            usage = resp.get("usage") or {}
            timings = resp.get("timings") or {}
            trial = {
                "run": r,
                "passed": grade["passed"],
                "reasons": grade["reasons"],
                "metrics": grade["metrics"],
                "parse_note": parse_note,
                "elapsed_s": resp["elapsed_s"],
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "prompt_per_sec": round(timings.get("prompt_per_second", 0.0), 1) if timings else None,
                "predicted_per_sec": round(timings.get("predicted_per_second", 0.0), 1) if timings else None,
                "raw_content": resp["content"],
                "reasoning": resp["reasoning"],
            }
            trials.append(trial)
            mark = "PASS" if grade["passed"] else "FAIL"
            print(
                f"[{args.label}] {case['task_id']} run {r}/{args.runs}: {mark} | "
                f"{resp['elapsed_s']}s | in={usage.get('prompt_tokens')} out={usage.get('completion_tokens')} | "
                f"reasons={grade['reasons']}"
            )

        report["cases"].append(
            {
                "task_id": case["task_id"],
                "name": case["name"],
                "passed_runs": case_pass,
                "total_runs": args.runs,
                "trials": trials,
            }
        )

    out_path = RESULTS_DIR / f"{args.label}_{ts}.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n=== SUMMARY [{args.label}]: {total_pass}/{total_trials} passed ===")
    print(f"Saved full report: {out_path}")
    return 0 if total_pass == total_trials else 1


if __name__ == "__main__":
    raise SystemExit(main())
