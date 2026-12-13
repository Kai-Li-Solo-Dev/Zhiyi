#!/usr/bin/env python3
"""harness gate：Gatekeeper（機械初審員）— 大坨失敗 Log 濾網 ＋ git diff 紅線冷血初審。"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

from zhiyi import command_backend  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi import paths as zhiyi_paths  # noqa: E402
from zhiyi.scout import gate_core  # noqa: E402
from zhiyi.scout.gate_bench import DIFF_GATE_SYSTEM_PROMPT, LOG_GATE_SYSTEM_PROMPT, MAP_GATE_SYSTEM_PROMPT  # noqa: E402
from zhiyi.scout.run_bench import call_chat, extract_json  # noqa: E402
from zhiyi.scout.scout import CHAT_URL, _ensure_server, _touch  # noqa: E402
from zhiyi.config import msg   # noqa: E402

LOG_FILTER_THRESHOLD = 3000   # 失敗輸出 > 3KB 才啟用本機 12B 過濾
MAX_INPUT_BYTES = 55_000      # 保留安全餘裕在 32K 窗口內
RAW_LOG_PATH = Path("/tmp/harness_gate_last.log")


def run_gate_log(cmd: str) -> str:
    """執行測試指令；成功或短輸出零 GPU 開銷，大坨失敗 log 自動壓成極簡失敗卡。"""
    argv = shlex.split(cmd)
    if not argv:
        raise ValueError(msg("gate log needs the test command to run", "gate log 缺少要執行的測試指令"))
    proc = subprocess.run(argv, shell=False, capture_output=True, text=True)
    combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    combined_bytes = len(combined.encode("utf-8"))

    if proc.returncode == 0:
        tail = "\n".join(combined.strip().splitlines()[-5:])
        return f"VERDICT: PASS (exit=0, {combined_bytes/1024:.1f}KB, 0s GPU)\n{tail}".strip()

    RAW_LOG_PATH.write_text(combined, encoding="utf-8")
    if combined_bytes <= LOG_FILTER_THRESHOLD:
        return f"VERDICT: FAIL (exit={proc.returncode}, {combined_bytes/1024:.1f}KB <= 3KB, raw)\n{combined.strip()}"

    ok, mode_or_err = _ensure_server()
    if not ok:
        return f"VERDICT: FAIL (exit={proc.returncode}, {mode_or_err})\n" + msg("full log: ", "完整 log：") + f"{RAW_LOG_PATH}\n" + "\n".join(combined.splitlines()[-30:])

    truncated = False
    payload = combined
    if combined_bytes > MAX_INPUT_BYTES:
        payload = combined[-MAX_INPUT_BYTES:] + "\n[LOG TRUNCATED: kept tail only]"
        truncated = True

    try:
        resp = call_chat(CHAT_URL, LOG_GATE_SYSTEM_PROMPT, payload, 0.0, 1024, 120, json_mode=True)
    finally:
        _touch()

    parsed, note = extract_json(resp["content"])
    if not isinstance(parsed, dict):
        return f"VERDICT: FAIL (gate_parse_error:{note})\n" + msg("full log: ", "完整 log：") + f"{RAW_LOG_PATH}\n" + "\n".join(combined.splitlines()[-30:])

    fails: list[Any] = parsed.get("failures") if isinstance(parsed.get("failures"), list) else []
    escalate = bool(parsed.get("escalate")) or truncated
    lines = [
        f"VERDICT: FAIL (exit={proc.returncode}｜failures={parsed.get('total_failures', len(fails))}｜escalate={str(escalate).lower()})"
    ]
    for f in fails:
        if not isinstance(f, dict):
            continue
        loc = f"{f.get('file', '?')}:L{f.get('line', '?')}"
        lines.append(f"- {f.get('case', 'unknown')} @ {loc}")
        lines.append(f"    {f.get('expected_vs_actual', '')}")
    card = "\n".join(lines)
    card_bytes = len(card.encode("utf-8"))
    saved = max(0.0, (1.0 - card_bytes / max(1, combined_bytes)) * 100.0)
    lines.append(
        f"[gate-log:{mode_or_err}] {combined_bytes/1024:.1f}KB → {card_bytes/1024:.1f}KB"
        + msg(" (saved ~{:.0f}% | {}s | raw log: {})", "（省 ~{:.0f}%｜{}s｜原始 log: {}）").format(saved, resp['elapsed_s'], RAW_LOG_PATH)
    )
    return "\n".join(lines)


def _call_gate_model(sys_prompt: str, user_prompt: str, start_dir: Path | None = None) -> tuple[dict[str, Any] | None, str]:
    """Dispatch gate diff/audit to `[models.gate]` (command / HTTP API) or default local 12B."""
    slot = zhiyi_config.get_slot("gate", start_dir)
    if command_backend.is_command_slot(slot):
        command_backend.validate_command_slot(slot, label="gate")
        content, elapsed = command_backend.run_command_slot(slot, sys_prompt, user_prompt, label="gate")
        return {"content": content, "elapsed_s": round(elapsed, 1)}, f"command:{slot['command'][0]}"

    gate_mode = str(slot.get("mode") or "").strip().lower()
    if slot.get("url") and gate_mode != "local_zone":
        chat_url = zhiyi_config.validate_http_url(str(slot["url"]), "models.gate.url")
        model_name = str(slot.get("model") or "deepseek-chat").strip()
        headers = {"Content-Type": "application/json"}
        api_key = zhiyi_config.resolve_api_key(slot, "gate")
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": model_name,
            "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
            "temperature": 0.0,
            "max_tokens": 2048,
        }
        t0 = time.time()
        req = urllib.request.Request(chat_url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=120) as resp:  # nosec B310
            data = json.loads(resp.read().decode("utf-8"))
        content = (data["choices"][0]["message"].get("content") or "").strip()
        return {"content": content, "elapsed_s": round(time.time() - t0, 1)}, f"api:{model_name}"

    ok, mode_or_err = _ensure_server()
    if not ok:
        return None, mode_or_err
    try:
        resp = call_chat(CHAT_URL, sys_prompt, user_prompt, 0.0, 2048, 120, json_mode=True)
    finally:
        _touch()
    return resp, mode_or_err


def _load_product_rules(product_dir: Path) -> str:
    sections: list[str] = []
    card = product_dir / "現況卡.md"
    if card.is_file():
        text = card.read_text(encoding="utf-8")
        m = re.search(r"##\s*5\..*", text, re.S)
        if m:
            bullets = [ln.strip() for ln in m.group(0).splitlines()[1:] if ln.strip().startswith("-")]
            if bullets:
                numbered = [f"- R{i}: {b.lstrip('- ').strip()}" for i, b in enumerate(bullets, start=1)]
                sections.append("RULES:\n" + "\n".join(numbered))
    if not sections:
        sections.append(gate_core.default_rules_block(zhiyi_config.get_lang(product_dir)))
    smap = zhiyi_paths.find_structure_map(product_dir)
    if smap.is_file():
        smap_txt = smap.read_text(encoding="utf-8", errors="ignore").strip()[:12000]
        if smap_txt:
            sections.append(f"STRUCTURE MAP ({smap.name}):\n{smap_txt}")
    try:
        cfg_dict, _ = zhiyi_config.load_config(product_dir)
        guard_cfg = (cfg_dict or {}).get("guard") or {}
        layer_lines = [
            f"- {k}: {guard_cfg[k]}"
            for k in ("strict", "shell", "sandbox")
            if guard_cfg.get(k)
        ]
        if layer_lines:
            sections.append("GUARD LAYERS ([guard]):\n" + "\n".join(layer_lines))
    except Exception:
        pass
    try:
        from zhiyi.guard import scope as guard_scope
        active_scope = guard_scope.load_scope(product_dir)
        if active_scope:
            sections.append(
                f"ACTIVE SCOPE BOUNDARY:\n- allow: {active_scope['allow']}\n- forbid: {active_scope['forbid']}"
            )
    except Exception:
        pass
    return "\n\n".join(sections)


def run_gate_map(target_str: str) -> str:
    """進 KP1 前對 structure_map.md / 結構圖.md 做冷血系統架構審查（只抓重大問題，沒重大問題就 PASS）。"""
    target = Path(target_str).expanduser().resolve()
    if target.is_dir():
        smap = zhiyi_paths.find_structure_map(target)
        pdir = target
    elif target.is_file():
        smap = target
        pdir = target.parent
    else:
        raise ValueError(msg("Product folder or structure map not found: {}", "找不到產品資料夾或結構圖：{}").format(target))
    if not smap.is_file():
        raise ValueError(msg("Structure map not found: {}", "找不到結構圖：{}").format(smap))

    map_text = smap.read_text(encoding="utf-8", errors="ignore").strip()
    if not map_text:
        return f"VERDICT: BLOCK\n- [BLOCK] B4: {smap.name} is empty"
    map_bytes = len(map_text.encode("utf-8"))
    truncated = map_bytes > MAX_INPUT_BYTES
    if truncated:
        map_text = map_text[:MAX_INPUT_BYTES] + f"\n[MAP TRUNCATED: total {map_bytes} bytes > {MAX_INPUT_BYTES} limit]"

    parts = [f"STRUCTURE MAP ({smap.name}):\n{map_text}"]
    acc = zhiyi_paths.find_acceptance(pdir)
    if acc.is_file():
        acc_txt = acc.read_text(encoding="utf-8", errors="ignore").strip()[:4000]
        if acc_txt:
            parts.append(f"ACCEPTANCE ({acc.name}):\n{acc_txt}")

    resp, mode_or_err = _call_gate_model(MAP_GATE_SYSTEM_PROMPT, "\n\n".join(parts), start_dir=pdir)
    if resp is None:
        return f"VERDICT: UNSURE\n{mode_or_err}"

    parsed, note = extract_json(resp["content"])
    if not isinstance(parsed, dict):
        return f"VERDICT: UNSURE (gate_parse_error:{note})\n{(resp['content'] or '')[:500]}"

    findings: list[Any] = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
    out = gate_core.format_map_verdict(findings, truncated)["lines"]
    out.append(f"[gate-map:{mode_or_err}] map {map_bytes/1024:.1f}KB" + msg(" | ", "｜") + f"{resp['elapsed_s']}s")
    return "\n".join(out)


def _collect_diff_with_untracked(pdir: Path) -> str:
    """Collect git diff HEAD (or git diff) plus untracked non-ignored files so new files are not silently skipped."""
    proc = subprocess.run(["git", "-C", str(pdir), "diff", "HEAD"], capture_output=True, text=True)
    if proc.returncode != 0:
        proc = subprocess.run(["git", "-C", str(pdir), "diff"], capture_output=True, text=True)
    chunks = [(proc.stdout or "").strip()]
    untracked = subprocess.run(["git", "-C", str(pdir), "ls-files", "--others", "--exclude-standard"], capture_output=True, text=True)
    for rel in (untracked.stdout or "").splitlines():
        fpath = pdir / rel
        if not fpath.is_file():
            continue
        body = fpath.read_text(encoding="utf-8", errors="ignore")
        chunks.append(gate_core.format_untracked_diff(rel, body, 8000))
    return "\n\n".join(c for c in chunks if c)


def run_gate_diff(product_dir_str: str) -> str:
    """對產品 repo 的 git diff 依紅線、結構圖與 scope 邊界做冷血系統初審（支援 [models.gate]）。"""
    pdir = Path(product_dir_str).expanduser().resolve()
    if not pdir.is_dir():
        raise ValueError(msg("Product folder not found: {}", "找不到產品資料夾：{}").format(pdir))

    diff_text = _collect_diff_with_untracked(pdir)
    if not diff_text:
        return msg("VERDICT: PASS ({}: no uncommitted changes, 0s GPU)", "VERDICT: PASS（{} 無未提交變更，0s GPU）").format(pdir.name)

    diff_bytes = len(diff_text.encode("utf-8"))
    if diff_bytes > MAX_INPUT_BYTES:
        diff_text = diff_text[:MAX_INPUT_BYTES] + f"\n[DIFF TRUNCATED: total {diff_bytes} bytes > {MAX_INPUT_BYTES} limit]"

    rules_block = _load_product_rules(pdir)
    user_prompt = f"{rules_block}\n\nGIT DIFF:\n{diff_text}"
    resp, mode_or_err = _call_gate_model(DIFF_GATE_SYSTEM_PROMPT, user_prompt, start_dir=pdir)
    if resp is None:
        return f"VERDICT: UNSURE\n{mode_or_err}"

    parsed, note = extract_json(resp["content"])
    if not isinstance(parsed, dict):
        return f"VERDICT: UNSURE (gate_parse_error:{note})\n{(resp['content'] or '')[:500]}"

    checks: list[Any] = parsed.get("checks") if isinstance(parsed.get("checks"), list) else []
    out = gate_core.format_diff_verdict(checks)["lines"]
    out.append(f"[gate-diff:{mode_or_err}] diff {diff_bytes/1024:.1f}KB" + msg(" | ", "｜") + f"{resp['elapsed_s']}s")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="harness gate — 系統級冷血初審（log / diff / map）")
    ap.add_argument("mode", choices=["log", "diff", "map"], help=msg("log (filter a failing log), diff (review git diff) or map (review structure_map.md before KP1)",
                                                                  "log（過濾失敗 log）、diff（審 git diff）或 map（進 KP1 前審 structure_map.md）"))
    ap.add_argument("target", help="log 模式為測試指令；diff 為產品資料夾；map 為產品資料夾或 structure_map.md")
    args = ap.parse_args()
    if args.mode == "log":
        out = run_gate_log(args.target)
    elif args.mode == "map":
        out = run_gate_map(args.target)
    else:
        out = run_gate_diff(args.target)
    print(out)
    return gate_core.verdict_exit_code(out)


if __name__ == "__main__":
    raise SystemExit(main())
