#!/usr/bin/env python3
"""harness scout：Maintainer 本機探勘副手（單卡 RTX 3060 Gemma 4 12B QAT，隨叫隨開、閒置自動歸還、逐字驗收）。"""

from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from zhiyi.config import msg
from zhiyi.scout.cases import _verify_verbatim
from zhiyi.scout.prompt import SCOUT_SYSTEM_PROMPT, build_scout_user_prompt
from zhiyi.scout.run_bench import call_chat, extract_json

HERE = Path(__file__).resolve().parent

PORT = 8015
BASE_URL = f"http://127.0.0.1:{PORT}"
HEALTH_URL = f"{BASE_URL}/health"
CHAT_URL = f"{BASE_URL}/v1/chat/completions"

# Optional test-override hooks (None = resolve lazily from env / zhiyi.toml)
LLAMA_BIN: str | None = None
MODEL_PATH: str | None = None
HARNESS_ZONE: str | None = None


def _get_llama_bin() -> str:
    if LLAMA_BIN is not None:
        return LLAMA_BIN
    from zhiyi import config as zhiyi_config
    return os.environ.get("ZHIYI_LLAMA_BIN") or zhiyi_config.get_tool_path("llama_server", "")


def _get_model_path() -> str:
    if MODEL_PATH is not None:
        return MODEL_PATH
    from zhiyi import config as zhiyi_config
    raw = os.environ.get("ZHIYI_SCOUT_MODEL") or zhiyi_config.get_slot("scout").get("model_path", "")
    return str(Path(raw).expanduser()) if raw else ""


def _get_harness_zone() -> str:
    if HARNESS_ZONE is not None:
        return HARNESS_ZONE
    from zhiyi import config as zhiyi_config
    return os.environ.get("ZHIYI_HARNESS_ZONE_BIN") or zhiyi_config.get_tool_path("harness_zone", "")
ZONE_NAME = "scout-gemma4"
TOUCH_FILE = Path("/tmp/scout_gemma4_last_used")
USAGE_LOG = HERE / "usage.jsonl"

MAX_TOTAL_BYTES = 72_000  # ~22K-26K tokens，安全保留在 32K 窗口內
MIN_FREE_MIB = 8500       # 3060 至少需 8.5GB 可用（實測開 32K 吃 7.7GB）
IDLE_TIMEOUT_S = 60       # 閒置 60 秒自動關閉歸還 3060


def _touch() -> None:
    TOUCH_FILE.write_text(str(int(time.time())), encoding="utf-8")


def _health_ok() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def _gpu0_free_mib() -> int | None:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--id=0",
                "--query-gpu=memory.free",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=5,
        ).strip()
        return int(out.splitlines()[0].strip())
    except Exception:
        return None


def _ensure_server(idle_s: int = IDLE_TIMEOUT_S) -> tuple[bool, str]:
    _touch()
    if _health_ok():
        return True, "warm"

    free_mib = _gpu0_free_mib()
    if free_mib is not None and free_mib < MIN_FREE_MIB:
        return (
            False,
            "STATUS: GPU_BUSY\n" + msg("RTX 3060 (GPU 0) has only {} MiB free (needs >= {} MiB; Inkling/Bolt may be using it). Use grep/read_file instead, or try again later.",
                                    "RTX 3060 (GPU 0) 僅剩 {} MiB（需 >= {} MiB，可能 Inkling/Bolt 正在使用）。請改用 grep/read_file 或稍後重試。").format(free_mib, MIN_FREE_MIB),
        )

    model_path = _get_model_path()
    llama_bin = _get_llama_bin()
    harness_zone = _get_harness_zone()
    if not model_path or not Path(model_path).is_file():
        return False, "STATUS: ERROR\n" + msg("Model file not found (set ZHIYI_SCOUT_MODEL or [models.scout] model_path): {}", "找不到模型檔（請設 ZHIYI_SCOUT_MODEL 或 [models.scout] model_path）：{}").format(model_path or "<unset>")
    if not llama_bin or not Path(llama_bin).is_file():
        return False, "STATUS: ERROR\n" + msg("llama-server not found (set ZHIYI_LLAMA_BIN or [tools] llama_server): {}", "找不到 llama-server（請設 ZHIYI_LLAMA_BIN 或 [tools] llama_server）：{}").format(llama_bin or "<unset>")
    if not harness_zone or not Path(harness_zone).is_file():
        return False, "STATUS: ERROR\n" + msg("harness-zone not found (set ZHIYI_HARNESS_ZONE_BIN or [tools] harness_zone): {}", "找不到 harness-zone（請設 ZHIYI_HARNESS_ZONE_BIN 或 [tools] harness_zone）：{}").format(harness_zone or "<unset>")

    # 在 harness-zone 內啟動 llama-server＋內建閒置自動關閉看門狗
    inner_cmd = (
        f"CUDA_VISIBLE_DEVICES=0 {shlex.quote(llama_bin)} "
        f"-m {shlex.quote(model_path)} --host 127.0.0.1 --port {PORT} "
        f"-c 32768 -ngl 99 -fa on -np 1 --reasoning-budget 0 & "
        f"LPID=$!; "
        f"while kill -0 $LPID 2>/dev/null; do "
        f"  sleep 10; "
        f"  LAST=$(cat {shlex.quote(str(TOUCH_FILE))} 2>/dev/null || echo 0); "
        f"  NOW=$(date +%s); "
        f"  if [ $((NOW - LAST)) -ge {int(idle_s)} ]; then kill $LPID 2>/dev/null; break; fi; "
        f"done; "
        f"wait $LPID 2>/dev/null || true"
    )
    res = subprocess.run(
        ["bash", harness_zone, "run", ZONE_NAME, inner_cmd],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if res.returncode != 0:
        err_msg = (res.stderr or res.stdout or "").strip()[:300]
        return (
            False,
            "STATUS: ERROR\n" + msg("Could not start {} through harness-zone (exit {}): {}",
                                  "無法透過 harness-zone 啟動 {}（exit {}）：{}").format(ZONE_NAME, res.returncode, err_msg),
        )

    for _ in range(40):  # 最多等 20 秒（實測約 5.4 秒）
        if _health_ok():
            _touch()
            return True, "cold"
        time.sleep(0.5)

    return False, "STATUS: ERROR\n" + msg("scout-gemma4 did not start in time (20s); check `bash ~/.local/bin/harness-zone logs scout-gemma4`.",
                                          "scout-gemma4 啟動逾時（20s），請檢查 `bash ~/.local/bin/harness-zone logs scout-gemma4`。")


def resolve_files(files_spec: str | list[str]) -> list[str]:
    if isinstance(files_spec, str):
        # 支援逗號或空白分隔
        tokens = [t.strip() for part in files_spec.split(",") for t in part.split() if t.strip()]
    else:
        tokens = [str(t).strip() for t in files_spec if str(t).strip()]

    resolved: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        expanded = str(Path(tok).expanduser())
        matches = sorted(glob.glob(expanded)) if any(ch in expanded for ch in "*?[") else [expanded]
        for m in matches:
            p = Path(m).resolve()
            if p.is_file():
                s = str(p)
                if s not in seen:
                    seen.add(s)
                    resolved.append(s)
            elif not matches or m == expanded:
                raise ValueError(msg("File not found: {}", "找不到檔案：{}").format(tok))
    if not resolved:
        raise ValueError(msg("Give at least one existing file.", "至少需要指定一個有效檔案。"))
    return resolved


def run_scout(
    query: str,
    files_spec: str | list[str],
    max_snippets: int = 10,
    idle_s: int = IDLE_TIMEOUT_S,
) -> str:
    files = resolve_files(files_spec)
    sizes = [(f, Path(f).stat().st_size) for f in files]
    total_bytes = sum(sz for _, sz in sizes)

    # 前置預算守門：超過 32K 安全線立刻煞車，零推論浪費
    if total_bytes > MAX_TOTAL_BYTES:
        detail = "\n".join(f"  - {f} ({sz/1024:.1f} KB)" for f, sz in sizes)
        return (
            "STATUS: STOP_SCOPE_EXCEEDED\n"
            "REASON: " + msg("the target files total {:.1f} KB, over the safety limit of {:.1f} KB (32K context guard). Split the files and scout them in batches:\n",
                              "目標檔案總計 {:.1f} KB，超過安全上限 {:.1f} KB（32K 窗口保護）。請拆分檔案分批探勘：\n").format(total_bytes/1024, MAX_TOTAL_BYTES/1024)
            + detail
        )

    ok, mode_or_err = _ensure_server(idle_s=idle_s)
    if not ok:
        return mode_or_err

    user_prompt = build_scout_user_prompt(
        task_id="scout",
        query=query,
        target_files=files,
        max_snippets=max_snippets,
        per_file_cap_bytes=None,
    )

    try:
        resp = call_chat(
            url=CHAT_URL,
            system_prompt=SCOUT_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.0,
            max_tokens=2048,
            timeout=120,
            json_mode=True,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return "STATUS: ERROR\n" + msg("Calling scout-gemma4 failed: {}", "呼叫 scout-gemma4 失敗：{}").format(exc)
    finally:
        _touch()

    parsed, parse_note = extract_json(resp["content"])
    if not isinstance(parsed, dict):
        return (
            "STATUS: ERROR\n" + msg("The model did not return valid JSON ({}):\n", "模型回傳非合法 JSON（{}）：\n").format(parse_note)
            + f"{(resp['content'] or '')[:600]}"
        )

    status = str(parsed.get("status") or "UNKNOWN")
    stop_reason = str(parsed.get("stop_reason") or "").strip()
    evidence: list[Any] = parsed.get("evidence") if isinstance(parsed.get("evidence"), list) else []

    out_lines = [f"STATUS: {status}"]
    if stop_reason:
        out_lines.append(f"STOP_REASON: {stop_reason}")

    verified = 0
    for item in evidence:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        s_line = int(item.get("start_line") or 0)
        e_line = int(item.get("end_line") or s_line)
        sym = str(item.get("symbol") or "").strip()
        verb = str(item.get("verbatim") or "").strip()
        v_ok, v_msg = _verify_verbatim(path, s_line, e_line, verb)
        if v_ok:
            verified += 1
            tag = "[OK]"
            if v_msg == "line_num_stripped_exact":
                verb = "\n".join(re.sub(r"^\s*L?\d+\s*[:|]\s?", "", vl, count=1) for vl in verb.splitlines())
        else:
            tag = f"[UNVERIFIED:{v_msg}]"
        loc = f"{path}:L{s_line}" if s_line == e_line else f"{path}:L{s_line}-L{e_line}"
        sym_part = f" ({sym})" if sym else ""
        out_lines.append(f"- {tag} {loc}{sym_part}")
        for vline in verb.splitlines():
            out_lines.append(f"    {vline}")

    card_text = "\n".join(out_lines)
    card_bytes = len(card_text.encode("utf-8"))
    saved_pct = max(0.0, (1.0 - card_bytes / max(1, total_bytes)) * 100.0)
    footer = (
        f"[scout:{mode_or_err}] " + msg("input {:.1f}KB → evidence card {:.1f}KB (saved ~{:.0f}% | {}s | {}/{} verified word for word)",
                                        "輸入 {:.1f}KB → 證據卡 {:.1f}KB（省 ~{:.0f}%｜{}s｜{}/{} 逐字驗過）").format(
            total_bytes / 1024, card_bytes / 1024, saved_pct, resp['elapsed_s'], verified, len(evidence))
    )
    final_output = f"{card_text}\n{footer}"

    # 記錄用量供日後對帳
    try:
        rec = {
            "ts": datetime.datetime.now().isoformat(timespec="seconds"),
            "mode": mode_or_err,
            "query": query[:120],
            "files": files,
            "input_bytes": total_bytes,
            "output_bytes": card_bytes,
            "saved_pct": round(saved_pct, 1),
            "elapsed_s": resp["elapsed_s"],
            "status": status,
            "evidence_count": len(evidence),
            "verified_count": verified,
        }
        with USAGE_LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass

    return final_output


def main() -> int:
    ap = argparse.ArgumentParser(description=msg("harness scout — local Gemma 4 12B scouting helper", "harness scout — 本機 Gemma 4 12B 探勘副手"))
    ap.add_argument("query", help=msg("one clear question to check", "單一明確的查證問題"))
    ap.add_argument("files", nargs="+", help=msg("target file paths (several files or globs)", "目標檔案路徑（支援多檔或 glob）"))
    ap.add_argument("--max-snippets", type=int, default=10)
    ap.add_argument("--idle-timeout", type=int, default=IDLE_TIMEOUT_S)
    args = ap.parse_args()
    try:
        print(run_scout(args.query, args.files, max_snippets=args.max_snippets, idle_s=args.idle_timeout))
        return 0
    except ValueError as exc:
        print(f"STATUS: ERROR\n{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
