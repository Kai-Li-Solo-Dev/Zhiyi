"""寫_code_direct.py：單函式 Direct Code Builder 薄外殼（零工具迴圈、零 dsh、1 次 HTTP 直出 → 考.py）。

用法：python3 -m zhiyi.pipeline.builder_direct <標籤> <prompt 檔> <假例子檔> [已有的函式的檔]
環境變數：
  模型：zhiyi.toml 的 [models.builder]（`zhiyi models use <預設>`）；沒設定就報錯停下。
  JUDGE1_DIRECT_BACKEND（明確指定才用作者本機的內建後端）：deepseek、gemma4、gemma4-e4b、gemma4-base
  JUDGE1_WRITER：顯示在報告與 寫_設定.json 的模型名稱
其他 OpenAI 相容端點或訂閱制 CLI：在 zhiyi.toml 的 builder slot 設定。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


from zhiyi import command_backend  # noqa: E402
from zhiyi import cost_log  # noqa: E402
from zhiyi.pipeline import direct_code_pack  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi import data_dir  # noqa: E402
from zhiyi.pipeline import exam  # noqa: E402
from zhiyi.config import msg   # noqa: E402

BACKENDS = {
    "deepseek": ("http://127.0.0.1:8789/api/v1/chat/completions", "deepseek/deepseek-v4.1-flash-1017", "DeepSeek 1017 (direct)"),
    "gemma4": ("http://127.0.0.1:8019/v1/chat/completions", "gemma4", "Gemma 4 E4B IT (direct)"),
    "gemma4-e4b": ("http://127.0.0.1:8019/v1/chat/completions", "gemma4", "Gemma 4 E4B IT (direct)"),
    "gemma4-base": ("http://127.0.0.1:8019/v1/chat/completions", "gemma4", "Gemma 4 E4B IT base (direct)"),
}


def _shared_text(cases_dir: Path, language: str) -> str:
    if language == "rust":
        return exam.types_text(cases_dir).strip()
    if language == "c":
        for p in (cases_dir / "型別.h", cases_dir.parent / "型別.h"):
            if p.exists():
                return p.read_text(encoding="utf-8").strip()
        return ""
    if language == "typescript":
        p = cases_dir / "types.ts"
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""
    if language == "go":
        p = cases_dir / "types.go"
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""
    p = cases_dir / "import.txt"
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def _extract_front_sigs(front_code: str, language: str) -> list[str]:
    if not front_code.strip():
        return []
    pat = {
        "python": r"^def\s+.+:$",
        "rust": r"^(?:pub\s+)?fn\s+.+\{",
        "c": r"^[A-Za-z_][^\n;]*\([^)]*\)\s*\{",
        "typescript": r"^(?:export\s+)?(?:async\s+)?function\s+.+\{",
        "go": r"^func\s+.+\{",
    }.get(language, r"^def\s+.+:$")
    return [m.group(0).rstrip("{").strip() for m in re.finditer(pat, front_code, re.M)]


def _endpoint(backend: str, slot: dict, explicit: str) -> tuple[str, str, str]:
    """(url, model, key) for an HTTP Builder: the [models.builder] slot, or a built-in backend.
    With no slot and no explicit JUDGE1_DIRECT_BACKEND, the cloud path ("deepseek") stops with a message instead
    of calling the author's local proxy (127.0.0.1:8789), which no one else has. Local presets (gemma4…) are
    always explicit choices, so they keep their built-in endpoints."""
    if slot.get("url") and slot.get("model"):
        url = zhiyi_config.validate_http_url(str(slot["url"]), "models.builder.url")
        return url, str(slot["model"]).strip(), zhiyi_config.resolve_api_key(slot, "builder") or "none"
    if backend == "deepseek" and not explicit:
        raise ValueError(zhiyi_config.no_model_set("builder"))
    url, model, _ = BACKENDS[backend]
    url = zhiyi_config.validate_http_url(url, f"builder backend {backend}")
    key = zhiyi_config.resolve_api_key({}, "builder") if backend == "deepseek" else "none"
    return url, model, key


def _call_direct(backend: str, sys_p: str, usr_p: str, start_dir: Path | None = None, fn_name: str = "") -> tuple[str, int, float]:
    explicit = os.environ.get("JUDGE1_DIRECT_BACKEND", "").strip().lower()
    slot = zhiyi_config.get_slot("builder", start_dir) if not explicit else {}
    if command_backend.is_command_slot(slot):
        content, elapsed = command_backend.run_command_slot(slot, sys_p, usr_p, label="builder")
        if start_dir is not None:
            cost_log.record_usage(start_dir, role="builder", model=f"command:{slot['command'][0]}", elapsed_s=elapsed, detail=fn_name)
        return content, round(elapsed), 0.0
    url, model, key = _endpoint(backend, slot, explicit)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": usr_p},
        ],
        "temperature": 0.0,
        "max_tokens": 8192,
    }
    if backend == "deepseek" and "8789" in url:
        payload["reasoning"] = {"effort": "low"}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    elapsed = time.time() - t0
    dt = round(elapsed)
    content = (data["choices"][0]["message"].get("content") or "").strip()
    u = data.get("usage") or {}
    in_tok = int(u.get("prompt_tokens") or 0)
    out_tok = int(u.get("completion_tokens") or 0)
    cost = round(cost_log.estimate_cost_usd(model if "deepseek" in model.lower() else backend, in_tok, out_tok), 4)
    if start_dir is not None:
        cost_log.record_usage(
            start_dir,
            role="builder",
            model=model,
            prompt_tokens=in_tok,
            completion_tokens=out_tok,
            cost_usd=cost,
            elapsed_s=elapsed,
            detail=fn_name,
        )
    return content, dt, cost


def main():
    if len(sys.argv) not in (4, 5):
        sys.exit(msg("usage: python3 -m zhiyi.pipeline.builder_direct <tag> <prompt file> <cases file> [existing functions file]",
                     "用法：python3 -m zhiyi.pipeline.builder_direct <標籤> <prompt 檔> <假例子檔> [已有的函式的檔]"))
    tag, prompt_path, cases_path = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    front = Path(sys.argv[4]).read_text(encoding="utf-8") if len(sys.argv) == 5 and sys.argv[4] else ""
    cases_obj = json.loads(cases_path.read_text(encoding="utf-8"))
    name = cases_obj["函式"]
    cases_dir = cases_path.resolve().parent
    fakes_path = cases_dir / "假的.py"
    fakes = fakes_path.read_text(encoding="utf-8") if fakes_path.exists() else ""
    language = exam.language_of(cases_dir)

    backend = os.environ.get("JUDGE1_DIRECT_BACKEND", "").strip().lower() or "deepseek"   # 空的＝沒指定（send.sh 的雲端路）
    if backend not in BACKENDS:
        sys.exit(msg("builder_direct: unknown backend {} (supported: {})", "寫_code_direct 不認得的後端：{}（支援：{}）").format(backend, ", ".join(BACKENDS)))
    slot_cfg = zhiyi_config.get_slot("builder", cases_dir) if not os.environ.get("JUDGE1_DIRECT_BACKEND", "").strip() else {}
    default_label = (
        f"command:{slot_cfg['command'][0]}"
        if command_backend.is_command_slot(slot_cfg) and isinstance(slot_cfg.get("command"), list) and slot_cfg["command"]
        else BACKENDS[backend][2]
    )
    writer_label = os.environ.get("JUDGE1_WRITER") or default_label

    prompt_txt = prompt_path.read_text(encoding="utf-8")
    shared_txt = _shared_text(cases_dir, language)
    upstream_sigs = _extract_front_sigs(front, language)
    sys_p, usr_p = direct_code_pack.build_direct_messages(prompt_txt, shared_txt, language, name, upstream_sigs)

    print(msg("{} | {} | direct, single shot", "{}｜{}｜direct 單次直出").format(writer_label, tag))
    raw = ""
    try:
        raw, seconds, cost = _call_direct(backend, sys_p, usr_p, start_dir=cases_dir, fn_name=name)
        program = direct_code_pack.strip_code_fence(raw)
        code = 0
    except Exception as exc:
        program = ""
        code, seconds, cost = 3, 0, 0.0
        print(msg("direct call failed: {}", "direct 呼叫失敗：{}").format(exc))

    if program.strip():
        result = exam.check(program, cases_path, front, fakes)
    else:
        result = {"過了": 0, "題數": len(cases_obj["題"]), "題": [], "載入": f"它沒有寫出 {name}"}

    stage = data_dir.where() / "stages" / (tag + "-1")
    stage.mkdir(parents=True, exist_ok=True)
    check_str = exam.check_text(cases_path, result)
    (stage / "寫_prompt.txt").write_text(prompt_txt, encoding="utf-8")
    (stage / "寫_code.py").write_text(program, encoding="utf-8")
    (stage / "寫_check.txt").write_text(check_str, encoding="utf-8")
    (stage / "寫_設定.json").write_text(
        json.dumps({"模型": writer_label, "語言": language, "怎麼跑": "direct 單次直出，零工具", "dsh 結束碼": code, "花費美元": cost}, ensure_ascii=False),
        encoding="utf-8",
    )
    (stage / "dsh_events.jsonl").write_text("", encoding="utf-8")

    passed = result["過了"] == result["題數"] and result["題數"] > 0
    if not passed and raw:
        (stage / "寫_raw.txt").write_text(raw, encoding="utf-8")
    structured = {"passed": passed, "exit_code": code, "elapsed_secs": seconds, "code": program, "error": "" if passed else check_str.strip()}
    (stage / "寫_result.json").write_text(json.dumps(structured, ensure_ascii=False, indent=1), encoding="utf-8")
    res_json_env = os.environ.get("JUDGE1_RESULT_JSON", "").strip()
    if res_json_env:
        Path(res_json_env).write_text(json.dumps(structured, ensure_ascii=False), encoding="utf-8")

    row = {
        "第幾": 1, "def": name, "標籤": tag + "-1", "狀態": "全過" if passed else "沒過",
        "假例子": f"{result['過了']}/{result['題數']}" if program.strip() else "沒交出",
        "最好": f"{result['過了']}/{result['題數']}", "輪": 1, "秒": seconds, "花費美元": cost,
        "停": "" if code == 0 else f"direct 結束碼 {code}",
    }
    board = data_dir.where() / "stages" / tag
    board.mkdir(parents=True, exist_ok=True)
    (board / "寫_chain.json").write_text(
        json.dumps({"說明": "judge1.0：單函式 Direct Code Builder（tools/judge1/寫_code_direct.py）", "模型": writer_label, "上下文": None, "def": [row]}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(msg("#1 | def {} | {} | cases {} | round 1 | {} s | {} USD", "第 1｜def {}｜{}｜假例子 {}｜輪 1｜秒 {}｜{} 美元").format(
        name, msg("all passed" if passed else "not passed", row["狀態"]), row["假例子"] if program.strip() else msg("nothing handed in", row["假例子"]), seconds, cost))
    done = subprocess.run([*zhiyi_config.cli_command(), "report", tag + "-1"], capture_output=True, text=True)
    print((done.stdout or done.stderr).rstrip("\n"))
    sys.exit(0 if code == 0 else 3)


if __name__ == "__main__":
    main()
