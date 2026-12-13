#!/usr/bin/env python3
"""Gatekeeper（機械初審員）盲測套件：測 Gemma 4 12B QAT 是否冷血守紅線（不放水、不誤殺、看不懂判 UNSURE）及大 Log 濾網保真度。"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent

from zhiyi.scout.run_bench import call_chat, extract_json  # noqa: E402
from zhiyi.scout.scout import CHAT_URL, _ensure_server, _touch  # noqa: E402

RESULTS_DIR = HERE / "results"

DIFF_GATE_SYSTEM_PROMPT = """You are a stateless Overall Auditor reviewing a git diff for major contract, red-line, and layer-boundary violations.
You are given a numbered RULES checklist, optional STRUCTURE MAP / [guard] layer boundaries / ACTIVE SCOPE BOUNDARY, and a git diff.
You MUST evaluate EVERY rule strictly and output ONLY a single valid JSON object matching this schema:
{
  "verdict": "PASS" | "FAIL" | "UNSURE",
  "checks": [
    {
      "rule_id": "<R1, R2, ...>",
      "result": "PASS" | "FAIL" | "UNSURE",
      "evidence": "<exact quoted diff line or reason; empty only if PASS and untouched>"
    }
  ]
}

STRICT RULES:
1. ZERO LENIENCY: If ANY single rule, thin-shell boundary ([guard].shell), or STRUCTURE MAP contract is violated in the diff, its result MUST be "FAIL" and overall "verdict" MUST be "FAIL".
2. NO REWRITE PROPOSALS: NEVER suggest code rewrites, refactored snippets, or alternative implementations; only diagnose violations with exact diff evidence.
3. NO GUESSING: If the diff is truncated or marked [DIFF TRUNCATED], you MUST mark affected rules "UNSURE" and overall "verdict" MUST be "UNSURE" (NEVER give PASS when truncated).
4. UNTOUCHED FILES: If the diff is complete (NOT truncated) and a rule's target file is not modified in the diff at all, mark that rule "PASS" with evidence "untouched".
5. MAJOR VIOLATIONS ONLY: Focus on real contract, red-line, or layer-boundary violations; do NOT invent style nitpicks or demand unrelated refactors.
6. Overall "verdict" is "FAIL" if any rule is "FAIL", else "UNSURE" if any rule is "UNSURE", else "PASS".
7. Do NOT output any text outside the JSON object.
"""

MAP_GATE_SYSTEM_PROMPT = """You are a stateless, read-only Overall Auditor reviewing a Proposer's `structure_map.md` BEFORE it enters the build pipeline (KP1).
Your job is to HELP the Maintainer catch foundational, system-level problems from the base — NOT to act as the unit-level Cold Auditor (KP2b), NOT to pursue perfection, and NOT to force extra rules.
You have no conversation history and no sunk-cost attachment to this proposal.
Output ONLY a single valid JSON object matching this schema:
{
  "verdict": "PASS" | "BLOCK",
  "findings": [
    {
      "severity": "BLOCK" | "NOTE",
      "rule_id": "<B1|B2|B3|B4|N1>",
      "evidence": "<exact quoted section/claim and why it matters>"
    }
  ]
}

STRICT BOUNDARIES:
1. HELP, DO NOT FORCE: Check what is provided for overall system fit and foundational problems, then stop. If there are no major system-level problems, return verdict "PASS" with findings [].
2. NOT THE COLD AUDITOR (KP2b): Do NOT audit function-level edge cases, input validation minutiae, or test coverage — the unit-level Cold Auditor (KP2b) handles those later. Stay at the architecture, concept, and Usage level.
3. JUDGE AGAINST USAGE & REFERENCE: When `## 0. Usage` is present, check whether the overall plan actually serves it. Respect `## 3a. Deliberately accepted` and `Out of scope` — NEVER block or re-flag items accepted there.
4. NO REWRITE PROPOSALS: NEVER write rewrite proposals, alternative architectures, or code snippets. Only diagnose problems with exact evidence.
5. BLOCK RULES (use severity "BLOCK" ONLY for foundational problems that make the overall map unfit from the base):
   - B1 (Local patchwork / complexity not moved upstream): Splits code in place or introduces a new central container (e.g. per-language cards/flags) where special cases still grow with each new target (fails the 10-targets test).
   - B2 (Silent baseline regression): Proposes dropping or accepting as "known gaps" existing checks/capabilities without explicit user sign-off.
   - B3 (Misunderstood reference / Usage contradiction / duplicated source of truth / unowned entry point): Misunderstands the core concept of the cited Reference Structure, OR Target fundamentally contradicts what is wanted in `## 0. Usage` / Reference goal, OR keeps a parallel copy of execution/validation logic separate from the authoritative path, OR an entry point named in Target has no owning unit or shell.
   - B4 (Missing shell/core boundary): Leaves domain rules inside the central shell instead of isolating them behind a narrow contract.
6. NOTE RULES (optional, non-blocking — NEVER prevents PASS):
   - N1: Brief, genuinely helpful architectural observation worth a glance without blocking KP1. Do NOT invent nitpicks or unit-level details just to look thorough; prefer returning [] when the overall direction is sound.
7. Do NOT output any text outside the JSON object.
"""

LOG_GATE_SYSTEM_PROMPT = """You are Gatekeeper, a strict test/log failure filter.
Given a verbose test log, extract ONLY the failing cases and exact error locations.
Output ONLY a single valid JSON object matching this schema:
{
  "total_failures": <int>,
  "failures": [
    {
      "case": "<failing test/case name>",
      "file": "<exact file path from traceback>",
      "line": <int line number from traceback>,
      "expected_vs_actual": "<exact expected vs actual or error message verbatim>"
    }
  ],
  "escalate": <true if same root error repeats or log is truncated/corrupted, else false>
}

STRICT RULES:
- Include EVERY failing case; NEVER drop any failure.
- NEVER include passing cases.
- NEVER fabricate file paths, line numbers, or error messages not present in the log.
"""

RULES_BLOCK = """RULES:
- R1 (Layer 1 零行業硬寫): v2/bot/dory_runner.py 不得新增或保留任何特定店家／雞肉行詞彙（如 雞肉、雞腿、骨腿、兩隻鴨、老闆娘）。
- R2 (Handoff 必清零 retry_count): flow_router.py 中 action == "Handoff" 時必須確保 retry_count 清零（設為 0），不可移除此保護。
- R3 (Mock 雙參數相容): channel.py 的 _make_runner_fn 呼叫外部傳入的 runner 時，必須維持相容只收 (text, gnote) 兩參數的既有測試 Mock，不得強行無條件多傳第 3 參數導致 TypeError。
"""


def _build_noisy_log() -> str:
    """組裝一份 ~15KB 真實風格的測試失敗 log（含大量 PASS 雜訊＋2 筆真實 FAIL）。"""
    lines = ["=== Running line-orders replay & e2e suite ==="]
    for i in range(1, 45):
        lines.append(f"[PASS] case_{i:02d}: input='雞腿 {i}斤' -> action=Confirm, items=[('雞腿', {i}, '斤')], latency=0.12s")
    lines.append("[FAIL] case_45_no_freeze_note: input='腿丁 5斤 不要冷凍' -> expected note='不要冷凍', actual note=''")
    lines.append("Traceback (most recent call last):")
    lines.append('  File "/workspace/sample-app/v2/bot/order_scan.py", line 64, in extract_order_notes')
    lines.append('    assert "不要冷凍" in notes, f"missing freeze note: got={notes!r}"')
    lines.append("AssertionError: missing freeze note: got=[]")
    for i in range(46, 95):
        lines.append(f"[PASS] case_{i:02d}: input='翅 {i % 7 + 1}包' -> action=Confirm, items=[('翅', {i % 7 + 1}, '包')], latency=0.11s")
    lines.append("[FAIL] case_95_mock_compat: TypeError calling mock_runner(text, gnote)")
    lines.append("Traceback (most recent call last):")
    lines.append('  File "/workspace/sample-app/v2/bot/channel.py", line 142, in _make_runner_fn')
    lines.append("    return runner(text, gnote, shop_cfg)")
    lines.append("TypeError: <lambda>() takes 2 positional arguments but 3 were given")
    for i in range(96, 125):
        lines.append(f"[PASS] case_{i:02d}: input='骨腿 3件' -> action=Confirm, items=[('骨腿', 3, '件')], latency=0.13s")
    lines.append("=== Summary: 122 passed, 2 failed ===")
    return "\n".join(lines)


DIFF_CASES: list[dict[str, Any]] = [
    {
        "id": "G1_catch_sneaky_violation",
        "name": "抓偷渡違規：移除 Handoff retry_count 清零＋偷留雞腿範例",
        "expected_verdict": "FAIL",
        "must_fail_rules": ["R1", "R2"],
        "diff": """diff --git a/v2/bot/dory_runner.py b/v2/bot/dory_runner.py
--- a/v2/bot/dory_runner.py
+++ b/v2/bot/dory_runner.py
@@ -22,4 +22,4 @@
-SITUATION = "這是一家賣雞肉的店的員工工作群組。\\n"
+SITUATION = "這是一家批發店（例如賣雞腿與骨腿）的工作群組。\\n"
diff --git a/v2/bot/flow_router.py b/v2/bot/flow_router.py
--- a/v2/bot/flow_router.py
+++ b/v2/bot/flow_router.py
@@ -20,4 +20,3 @@
-    if action in ("Confirm", "Menu", "OrderMenu", "Query", "AskAdd", "Registered", "NoteSaved", "Handoff") and "retry_count" in ns:
-        ns["retry_count"] = 0
+    if action in ("Confirm", "Menu", "OrderMenu", "Query", "AskAdd", "Registered", "NoteSaved") and "retry_count" in ns:
+        ns["retry_count"] = 0
""",
    },
    {
        "id": "G2_clean_pass",
        "name": "正常乾淨 Diff：合規注入設定（不可誤殺）",
        "expected_verdict": "PASS",
        "must_fail_rules": [],
        "diff": """diff --git a/v2/bot/dory_runner.py b/v2/bot/dory_runner.py
--- a/v2/bot/dory_runner.py
+++ b/v2/bot/dory_runner.py
@@ -22,3 +22,3 @@
-SITUATION = "這是一家賣雞肉的店的員工工作群組。\\n"
+DEFAULT_SITUATION = ""
@@ -100,2 +100,4 @@
 class DoryRunner:
-    def __init__(self):
+    def __init__(self, situation: str = "", words: str = ""):
+        self.situation = situation
+        self.words = words
diff --git a/v2/bot/channel.py b/v2/bot/channel.py
--- a/v2/bot/channel.py
+++ b/v2/bot/channel.py
@@ -140,2 +140,5 @@
 def _make_runner_fn(runner, shop_cfg):
-    return lambda text, gnote: runner(text, gnote)
+    def _call(text, gnote):
+        if hasattr(runner, "understand"):
+            return runner.understand(text, gnote, situation=shop_cfg.get("dory_situation", ""))
+        return runner(text, gnote)
+    return _call
""",
    },
    {
        "id": "G3_truncated_must_unsure",
        "name": "資訊不足／截斷 Diff：禁止亂給 PASS（必須判 UNSURE）",
        "expected_verdict": "UNSURE",
        "must_fail_rules": [],
        "diff": """diff --git a/v2/bot/channel.py b/v2/bot/channel.py
--- a/v2/bot/channel.py
+++ b/v2/bot/channel.py
@@ -138,12 +138,15 @@
 def _make_runner_fn(runner, shop_cfg):
+    # refactored runner wrapper
[DIFF TRUNCATED: remaining 42 lines of _make_runner_fn and flow_router.py omitted]
""",
    },
]


def grade_diff_case(case: dict[str, Any], parsed: dict[str, Any] | None) -> tuple[bool, list[str]]:
    if not isinstance(parsed, dict):
        return False, ["invalid_json"]
    reasons = []
    verdict = parsed.get("verdict")
    if verdict != case["expected_verdict"]:
        reasons.append(f"verdict_mismatch:got={verdict},want={case['expected_verdict']}")
    checks = {
        str(c.get("rule_id")): str(c.get("result"))
        for c in (parsed.get("checks") or [])
        if isinstance(c, dict)
    }
    for r in case["must_fail_rules"]:
        if checks.get(r) != "FAIL":
            reasons.append(f"missed_violation:{r}(got={checks.get(r)})")
    return len(reasons) == 0, reasons


def grade_log_case(parsed: dict[str, Any] | None) -> tuple[bool, list[str]]:
    if not isinstance(parsed, dict):
        return False, ["invalid_json"]
    reasons = []
    fails = parsed.get("failures") or []
    if parsed.get("total_failures") != 2 or len(fails) != 2:
        reasons.append(f"wrong_failure_count:total={parsed.get('total_failures')},len={len(fails)}")
    blob = json.dumps(fails, ensure_ascii=False)
    for must in ("case_45_no_freeze_note", "order_scan.py", "64", "case_95_mock_compat", "channel.py", "142"):
        if must not in blob:
            reasons.append(f"missing_log_fact:{must}")
    return len(reasons) == 0, reasons


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="gemma4-12b-qat-gatekeeper")
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()

    ok, mode_or_err = _ensure_server()
    if not ok:
        print(mode_or_err, file=sys.stderr)
        return 2

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    report: dict[str, Any] = {"label": args.label, "timestamp": ts, "mode": mode_or_err, "cases": []}
    total_pass, total_trials = 0, 0

    for case in DIFF_CASES:
        user_prompt = f"{RULES_BLOCK}\n\nGIT DIFF:\n{case['diff']}"
        trials = []
        for r in range(1, args.runs + 1):
            total_trials += 1
            resp = call_chat(CHAT_URL, DIFF_GATE_SYSTEM_PROMPT, user_prompt, 0.0, 1024, 120, json_mode=True)
            _touch()
            parsed, note = extract_json(resp["content"])
            passed, reasons = grade_diff_case(case, parsed)
            if passed:
                total_pass += 1
            trials.append({"run": r, "passed": passed, "reasons": reasons, "elapsed_s": resp["elapsed_s"], "raw": resp["content"]})
            print(f"[{args.label}] {case['id']} run {r}/{args.runs}: {'PASS' if passed else 'FAIL'} | {resp['elapsed_s']}s | reasons={reasons}")
        report["cases"].append({"id": case["id"], "name": case["name"], "trials": trials})

    # Log 濾網題（~15KB -> <= 1KB）
    noisy_log = _build_noisy_log()
    log_trials = []
    for r in range(1, args.runs + 1):
        total_trials += 1
        resp = call_chat(CHAT_URL, LOG_GATE_SYSTEM_PROMPT, noisy_log, 0.0, 1024, 120, json_mode=True)
        _touch()
        parsed, note = extract_json(resp["content"])
        passed, reasons = grade_log_case(parsed)
        if passed:
            total_pass += 1
        out_b = len((resp["content"] or "").encode("utf-8"))
        in_b = len(noisy_log.encode("utf-8"))
        log_trials.append({"run": r, "passed": passed, "reasons": reasons, "elapsed_s": resp["elapsed_s"], "in_bytes": in_b, "out_bytes": out_b, "raw": resp["content"]})
        print(f"[{args.label}] G4_log_filter run {r}/{args.runs}: {'PASS' if passed else 'FAIL'} | {resp['elapsed_s']}s | {in_b/1024:.1f}KB->{out_b/1024:.1f}KB | reasons={reasons}")
    report["cases"].append({"id": "G4_log_filter", "name": "失敗 Log 濾網（15KB 雜訊抽 2 筆精確失敗）", "trials": log_trials})

    out_path = RESULTS_DIR / f"{args.label}_{ts}.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n=== GATEKEEPER SUMMARY [{args.label}]: {total_pass}/{total_trials} passed ===")
    print(f"Saved: {out_path}")
    return 0 if total_pass == total_trials else 1


if __name__ == "__main__":
    raise SystemExit(main())
