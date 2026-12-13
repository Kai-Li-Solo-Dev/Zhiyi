"""薄 I/O 外殼：KP2→KP3 跨文件冷血只讀審查（本機 Gemma 4 12B CPT，隨叫隨開、閒置歸還 3060）。"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


from zhiyi import command_backend  # noqa: E402
from zhiyi import cost_log  # noqa: E402
from zhiyi.pipeline import gemma12b_zone  # noqa: E402
from zhiyi.pipeline import kp_audit_pack  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi import paths as zhiyi_paths  # noqa: E402
from zhiyi.pipeline import keypoints as KP  # noqa: E402
from zhiyi.config import msg   # noqa: E402


def _summarize_cases(folder: Path) -> str:
    lines: list[str] = []
    for cp in sorted(folder.glob("cases_*.json")):
        try:
            obj = json.loads(cp.read_text(encoding="utf-8"))
        except Exception:
            continue
        fn = obj.get("函式") or cp.stem.removeprefix("cases_")
        lines.append(f"### {fn} ({cp.name})")
        for it in obj.get("題") or []:
            if not isinstance(it, dict):
                continue
            name = it.get("名字", "")
            reqs = it.get("reqs") or it.get("需求") or []
            args_s = json.dumps(it.get("參數"), ensure_ascii=False)
            exp_s = json.dumps(it.get("預期"), ensure_ascii=False)
            if len(args_s) > 140:
                args_s = args_s[:137] + "..."
            if len(exp_s) > 120:
                exp_s = exp_s[:117] + "..."
            req_tag = f" [reqs={reqs}]" if reqs else ""
            lines.append(f"- {name}{req_tag}: args={args_s} -> expected={exp_s}")
    return "\n".join(lines)


def run_audit(folder_str: str) -> tuple[bool, str]:
    folder = Path(folder_str).expanduser().resolve()
    words_p = zhiyi_paths.find_spec(folder)
    design_p = zhiyi_paths.find_design(folder)
    if not words_p.is_file() or not design_p.is_file():
        if zhiyi_config.get_lang() == "zh-TW":
            raise ValueError(msg("Missing spec.md/原話.md or design.md/設計.md: {}", "缺少 spec.md/原話.md 或 design.md/設計.md：{}").format(folder))
        raise ValueError(f"Missing spec.md or design.md in {folder}")
    mode = KP.parse_mode(folder)
    smap_rel = mode.get("structure_map") or ""
    smap_p = (folder / smap_rel).resolve() if smap_rel else zhiyi_paths.find_structure_map(folder.parent.parent)
    smap_txt = smap_p.read_text(encoding="utf-8") if smap_p.is_file() else ""
    words_txt = words_p.read_text(encoding="utf-8")
    winfo = KP.parse_words_md(words_txt)
    reqs = winfo.get("requirements") or []
    req_ids = [rid for rid, _ in reqs]
    cases_summary = _summarize_cases(folder)
    lang = zhiyi_config.get_lang()
    sys_p, usr_p = kp_audit_pack.build_audit_messages(
        folder.name,
        smap_txt,
        words_txt,
        design_p.read_text(encoding="utf-8"),
        reqs=reqs,
        cases_summary=cases_summary,
        lang=lang,
    )
    slot = zhiyi_config.get_slot("auditor", folder)
    use_command = command_backend.is_command_slot(slot)
    auditor_mode = str(slot.get("mode") or "").strip().lower()
    use_cloud = auditor_mode == "cloud" or (not auditor_mode and zhiyi_config.get_runtime_mode(folder) == "cloud" and bool(slot.get("url")))
    chat_url = model_name = ""
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if use_command:
        command_backend.validate_command_slot(slot, label="auditor")
    elif use_cloud:
        chat_url = zhiyi_config.validate_http_url(str(slot.get("url") or ""), "models.auditor.url")
        model_name = str(slot.get("model") or "deepseek-chat").strip()
        api_key = zhiyi_config.resolve_api_key(slot, "auditor")
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
    else:
        idle_s = int(slot.get("idle_seconds", 300))
        chat_url = zhiyi_config.validate_http_url(gemma12b_zone.ensure_server(idle_s=idle_s), "auditor local url")
        model_name = str(slot.get("model") or "gemma12b").strip()
    t0 = time.time()
    audit_in = audit_out = 0

    def _call_auditor(user_msg: str) -> str:
        nonlocal audit_in, audit_out
        if use_command:
            content, _ = command_backend.run_command_slot(slot, sys_p, user_msg, label="auditor")
            return content
        payload = {
            "model": model_name,
            "messages": [{"role": "system", "content": sys_p}, {"role": "user", "content": user_msg}],
            "temperature": 0.2,
            "max_tokens": 4096,
        }
        req = urllib.request.Request(
            chat_url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:  # nosec B310
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            raise ValueError(zhiyi_config.model_call_failed("auditor", chat_url, exc)) from exc
        if not use_cloud:
            gemma12b_zone.touch()
        u = data.get("usage") or {}
        audit_in += int(u.get("prompt_tokens") or 0)
        audit_out += int(u.get("completion_tokens") or 0)
        return (data["choices"][0]["message"].get("content") or "").strip()

    raw = _call_auditor(usr_p)
    verdict = kp_audit_pack.parse_audit_verdict(raw, req_ids=req_ids)
    if req_ids and (verdict.get("invalid_flag") or verdict.get("missing_reqs")):
        retry_note = (
            "\n\n[AUDIT RETRY REQUIREMENT]\n"
            "Your previous response skipped required REQ-<id> lines or emitted a vague FLAG without citing specific REQ-<id> numbers.\n"
            f"You MUST output one line `REQ-<id>: PASS - ...` or `REQ-<id>: FLAG - ...` for EVERY requirement ({', '.join(f'REQ-{r}' for r in req_ids)}), "
            "and end with a standalone `VERDICT: PASS` or `VERDICT: FLAG` line."
        )
        raw = _call_auditor(usr_p + retry_note)
        verdict = kp_audit_pack.parse_audit_verdict(raw, req_ids=req_ids)
    elapsed = time.time() - t0
    auditor_label = f"command:{slot['command'][0]}" if use_command else model_name
    cost_log.record_usage(
        folder,
        role="auditor",
        model=auditor_label,
        prompt_tokens=audit_in,
        completion_tokens=audit_out,
        elapsed_s=elapsed,
        detail=verdict["verdict"],
    )
    if verdict["ok"]:
        KP.record_audit_pass(folder, model=auditor_label)
    else:
        KP.clear_audit_pass(folder)
    summary = kp_audit_pack.format_audit_summary(
        folder.name, verdict, elapsed, unit_path=str(folder), lang=lang
    )
    report_name = "audit_report.md" if words_p.name == "spec.md" else "審查報告.md"
    (folder / report_name).write_text(summary + "\n", encoding="utf-8")
    return verdict["ok"], summary


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(zhiyi_config.msg("Usage: python3 -m zhiyi.pipeline.audit_kp <unit folder>",
                                  "用法：python3 -m zhiyi.pipeline.audit_kp <單元資料夾>"))
    try:
        ok, summary = run_audit(sys.argv[1])
    except Exception as e:
        sys.exit(str(e))
    print(summary)
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
