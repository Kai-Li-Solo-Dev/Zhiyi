from typing import Any


def format_finding_line(tag: Any, rid: Any, evidence: Any | None) -> str:
    ev = str(evidence or "").strip()
    return f"- [{tag}] {rid}: {ev}" if ev else f"- [{tag}] {rid}"


def normalize_check_result(result):
    if not isinstance(result, str):
        return "UNSURE"
    norm = result.strip().upper()
    return norm if norm in ("PASS", "FAIL") else "UNSURE"


def format_map_verdict(findings, truncated):
    sevs = []
    body = []
    for f in findings:
        if not isinstance(f, dict):
            continue
        sev = str(f.get("severity", "NOTE")).strip().upper()
        sevs.append(sev)
        body.append(format_finding_line(sev, f.get("rule_id", "?"), f.get("evidence")))
    verdict = "BLOCK" if "BLOCK" in sevs else ("PASS", "UNSURE")[bool(truncated)]
    lines = [f"VERDICT: {verdict}"] + body
    return {"verdict": verdict, "lines": lines}


def format_diff_verdict(checks):
    decisions = []
    body = []
    for c in checks:
        if not isinstance(c, dict):
            continue
        decisions.append(normalize_check_result(c.get("result")))
        body.append(format_finding_line(c.get("result", "?"), c.get("rule_id", "?"), c.get("evidence")))
    rank = {"PASS": 0, "UNSURE": 1, "FAIL": 2}
    verdict = max(decisions, key=rank.get, default="UNSURE")
    lines = [f"VERDICT: {verdict}"] + body
    return {"verdict": verdict, "lines": lines}


def format_untracked_diff(rel_path, content, max_chars):
    rel = rel_path.strip()
    if not rel:
        return ""
    limit = max(0, max_chars)
    snippet = content[:limit]
    added = ["+" + line for line in snippet.splitlines()]
    header = f"diff --git a/{rel} b/{rel}\nnew file\n--- /dev/null\n+++ b/{rel}"
    return "\n".join([header] + added)


def verdict_exit_code(output_text):
    first = (output_text.splitlines() or [""])[0].strip()
    if first.startswith(("VERDICT: BLOCK", "VERDICT: FAIL")):
        return 1
    return 0


def default_rules_block(lang):
    zh = "RULES:\n- R1 (零破壞契約): 不得移除既有防呆、熔斷、或錯誤處理邏輯。\n- R2 (零硬寫敏感/特定環境資料): 不得在核心程式碼硬寫金鑰、個人帳號或單一店家專屬字樣。"
    en = "RULES:\n- R1 (No silent contract regression): Do not remove existing guards, circuit breakers, or error handling.\n- R2 (No hardcoded secrets/environment): Do not hardcode credentials, personal accounts, or single-tenant strings in core code."
    return zh if lang == "zh-TW" else en
