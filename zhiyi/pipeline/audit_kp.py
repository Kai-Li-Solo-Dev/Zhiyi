"""薄 I/O 外殼：KP2→KP3 跨文件冷血只讀審查（本機 Gemma 4 12B CPT，隨叫隨開、閒置歸還 3060）。"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


from zhiyi import command_backend  # noqa: E402
from zhiyi import cost_log  # noqa: E402
from zhiyi.pipeline import design_parser  # noqa: E402
from zhiyi.pipeline import gemma12b_zone  # noqa: E402
from zhiyi.pipeline import kp_audit_pack  # noqa: E402
from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi import paths as zhiyi_paths  # noqa: E402
from zhiyi.pipeline import keypoints as KP  # noqa: E402
from zhiyi.config import msg   # noqa: E402

AUDIT_BASELINE_FILE = ".audit_baseline.json"
AUDIT_BATCH_MAX_FNS = 10   # more functions than this -> cut in half, audit in two batches


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _norm_req_id(rid) -> str:
    return str(int(str(rid)))


def _split_design_sections(design_txt: str) -> tuple[str, dict[str, str]]:
    """Split design.md into (non-function scaffold text, {fn_name: section_text})."""
    lines = design_txt.splitlines()
    starts = design_parser.find_function_starts(lines)
    fn_blocks: dict[str, str] = {}
    covered_idx: set[int] = set()
    for idx, (start_i, name) in enumerate(starts):
        next_start = starts[idx + 1][0] if idx + 1 < len(starts) else len(lines)
        end_i = design_parser.block_end(lines, start_i, next_start)
        block_lines = [ln for ln in lines[start_i:end_i] if not ln.strip().startswith(("- compare：", "- compare:"))]
        fn_blocks[name] = "\n".join(block_lines).strip()
        covered_idx.update(range(start_i, end_i))
    scaffold = "\n".join(ln for i, ln in enumerate(lines) if i not in covered_idx).strip()
    return scaffold, fn_blocks


def _compute_section_hashes(folder: Path, words_txt: str, design_txt: str) -> dict[str, object]:
    """Compute per-section hashes so `--only` can verify everything outside scope is unchanged."""
    scaffold, fn_blocks = _split_design_sections(design_txt)
    cases_hashes: dict[str, str] = {}
    for cp in sorted(folder.glob("cases_*.json")):
        fn = cp.stem.removeprefix("cases_")
        cases_hashes[fn] = _sha256(cp.read_text(encoding="utf-8"))
    return {
        "spec": _sha256(words_txt),
        "scaffold": _sha256(scaffold),
        "functions": {k: _sha256(v) for k, v in fn_blocks.items()},
        "cases": cases_hashes,
    }


def _save_audit_baseline(folder: Path, words_txt: str, design_txt: str, verdict: dict) -> None:
    payload = _compute_section_hashes(folder, words_txt, design_txt)
    payload["verdict"] = verdict["verdict"]
    payload["flagged_reqs"] = list(verdict.get("flagged_reqs") or [])
    payload["missing_reqs"] = list(verdict.get("missing_reqs") or [])
    payload["invalid_flag"] = bool(verdict.get("invalid_flag"))
    (folder / AUDIT_BASELINE_FILE).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _load_audit_baseline(folder: Path) -> dict:
    bp = folder / AUDIT_BASELINE_FILE
    if not bp.is_file():
        raise ValueError(msg(
            f"--only requires a prior full audit baseline ({AUDIT_BASELINE_FILE}); run `zhiyi audit {folder}` first",
            f"--only 需要先有一次完整審查基準（{AUDIT_BASELINE_FILE}）；請先執行 `zhiyi audit {folder}`",
        ))
    try:
        data = json.loads(bp.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(msg(
            f"Unreadable {AUDIT_BASELINE_FILE}; run full `zhiyi audit {folder}`",
            f"{AUDIT_BASELINE_FILE} 無法讀取；請重跑完整 `zhiyi audit {folder}`",
        )) from exc
    return data if isinstance(data, dict) else {}


def _check_untouched_unchanged(cur: dict, base: dict, only_set: set[str], folder: Path) -> None:
    if cur["spec"] != base.get("spec") or cur["scaffold"] != base.get("scaffold"):
        raise ValueError(msg(
            f"spec.md or design.md structure/coverage changed since last full audit; run full `zhiyi audit {folder}`",
            f"spec.md 或 design.md 的結構／需求覆蓋表已變動；請重跑完整 `zhiyi audit {folder}`",
        ))
    base_fns = base.get("functions") or {}
    base_cases = base.get("cases") or {}
    if set(cur["functions"].keys()) != set(base_fns.keys()):
        raise ValueError(msg(
            f"Function list changed since last full audit; run full `zhiyi audit {folder}`",
            f"函式清單已變動；請重跑完整 `zhiyi audit {folder}`",
        ))
    all_keys = (set(cur["functions"]) | set(cur["cases"]) | set(base_cases)) - only_set
    changed = [
        fn for fn in sorted(all_keys)
        if cur["functions"].get(fn) != base_fns.get(fn) or cur["cases"].get(fn) != base_cases.get(fn)
    ]
    if changed:
        raise ValueError(msg(
            f"Un-audited changes outside --only ({', '.join(changed)}); include them in --only or run full `zhiyi audit {folder}`",
            f"--only 範圍外仍有未審變動（{', '.join(changed)}）；請加入 --only 或重跑完整 `zhiyi audit {folder}`",
        ))


def _check_baseline_flags(base: dict, mapped_rids: set[str], folder: Path) -> None:
    unresolved = {_norm_req_id(r) for r in (base.get("flagged_reqs") or []) + (base.get("missing_reqs") or [])}
    if base.get("verdict") != "PASS" and (base.get("invalid_flag") or not unresolved):
        raise ValueError(msg(
            f"Prior audit ended in an unscoped FLAG; run full `zhiyi audit {folder}`",
            f"前次審查為未定位到具體需求的 FLAG；請重跑完整 `zhiyi audit {folder}`",
        ))
    uncovered = sorted(unresolved - mapped_rids)
    if uncovered:
        reqs_s = ", ".join(f"REQ-{r}" for r in uncovered)
        raise ValueError(msg(
            f"Prior audit still has unresolved FLAG/missing REQ outside --only ({reqs_s}); include those functions or run full `zhiyi audit {folder}`",
            f"前次審查仍有範圍外的未解或漏審需求（{reqs_s}）；請一併納入 --only 或重跑完整 `zhiyi audit {folder}`",
        ))


def _slice_for_only(folder: Path, words_txt: str, design_txt: str, reqs: list, only_list: list[str]) -> None:
    """Fail closed unless `--only` is safe against the last full-audit baseline."""
    base = _load_audit_baseline(folder)
    cur = _compute_section_hashes(folder, words_txt, design_txt)
    _, fn_blocks = _split_design_sections(design_txt)
    missing_fns = [fn for fn in only_list if fn not in fn_blocks]
    if missing_fns:
        raise ValueError(msg(
            f"Unknown function(s) in --only: {', '.join(missing_fns)}",
            f"--only 指定了 design.md 中不存在的函式：{', '.join(missing_fns)}",
        ))
    only_set = set(only_list)
    _check_untouched_unchanged(cur, base, only_set, folder)
    cov = design_parser.parse_coverage(design_txt, design_txt.splitlines())
    if not cov:
        raise ValueError(msg(
            f"design.md has no Requirement Coverage map; run full `zhiyi audit {folder}`",
            f"design.md 缺少需求覆蓋表；請重跑完整 `zhiyi audit {folder}`",
        ))
    mapped_rids = {_norm_req_id(rid) for rid, fns in cov.items() if only_set.intersection(fns)}
    scoped_reqs = [(rid, rtxt) for rid, rtxt in reqs if _norm_req_id(rid) in mapped_rids]
    if not scoped_reqs:
        raise ValueError(msg(
            f"No requirements mapped to --only ({', '.join(only_list)}); run full `zhiyi audit {folder}`",
            f"--only（{', '.join(only_list)}）未對應到任何編號需求；請重跑完整 `zhiyi audit {folder}`",
        ))
    _check_baseline_flags(base, mapped_rids, folder)


def _summarize_cases(folder: Path, only_fns: list[str] | None = None) -> str:
    only_set = set(only_fns) if only_fns else None
    lines: list[str] = []
    for cp in sorted(folder.glob("cases_*.json")):
        stem_fn = cp.stem.removeprefix("cases_")
        if only_set is not None and stem_fn not in only_set:
            continue
        try:
            obj = json.loads(cp.read_text(encoding="utf-8"))
        except Exception:
            continue
        fn = obj.get("函式") or stem_fn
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


def _prepare_audit_inputs(folder: Path, words_p: Path, design_p: Path, only_list: list[str]) -> tuple[str, str, str, list]:
    words_txt = words_p.read_text(encoding="utf-8")
    design_txt = design_p.read_text(encoding="utf-8")
    reqs = KP.parse_words_md(words_txt).get("requirements") or []
    if only_list:
        _slice_for_only(folder, words_txt, design_txt, reqs, only_list)
        return "", words_txt, design_txt, reqs
    mode = KP.parse_mode(folder)
    smap_rel = mode.get("structure_map") or ""
    smap_p = (folder / smap_rel).resolve() if smap_rel else zhiyi_paths.find_structure_map(folder.parent.parent)
    smap_txt = smap_p.read_text(encoding="utf-8") if smap_p.is_file() else ""
    return smap_txt, words_txt, design_txt, reqs


def _halve_if_large(fns: list[str]) -> list[list[str]]:
    """More than AUDIT_BATCH_MAX_FNS functions for the auditor -> cut in half, two batches."""
    if len(fns) <= AUDIT_BATCH_MAX_FNS:
        return [fns]
    mid = (len(fns) + 1) // 2
    return [fns[:mid], fns[mid:]]


def _slice_batch(design_txt: str, reqs: list, fns: list[str], keep_unmapped: bool) -> tuple[str, list]:
    """Design blocks of `fns` and the requirements mapped to them (all requirements if no coverage map)."""
    _, fn_blocks = _split_design_sections(design_txt)
    cov = design_parser.parse_coverage(design_txt, design_txt.splitlines())
    if not cov:
        return "\n\n".join(fn_blocks[f] for f in fns if f in fn_blocks), list(reqs)
    fset = set(fns)
    mapped = {_norm_req_id(rid) for rid, owners in cov.items() if fset.intersection(owners)}
    unmapped = ({_norm_req_id(r) for r, _ in reqs} - {_norm_req_id(rid) for rid in cov}) if keep_unmapped else set()
    scoped = [(rid, rtxt) for rid, rtxt in reqs if _norm_req_id(rid) in mapped | unmapped]
    return "\n\n".join(fn_blocks[f] for f in fns if f in fn_blocks), scoped


def _batch_messages(folder: Path, inputs: tuple, fns: list[str], batch_no: int, only_list: list[str], lang: str):
    """System/user prompts and REQ ids for one batch of functions."""
    smap_txt, words_txt, design_txt, reqs = inputs
    whole = batch_no == 0 and not only_list
    design_part, batch_reqs = (design_txt, reqs) if whole else _slice_batch(design_txt, reqs, fns, keep_unmapped=not only_list)
    cases = _summarize_cases(folder) if whole else _summarize_cases(folder, only_fns=fns)
    sys_p, usr_p = kp_audit_pack.build_audit_messages(
        folder.name, smap_txt, words_txt, design_part,
        reqs=batch_reqs, cases_summary=cases, lang=lang, only_fns=fns if only_list else None,
    )
    if batch_no and not only_list:
        usr_p = msg(
            f"Batch {batch_no}/2: audit ONLY these functions: {', '.join(fns)}\n\n",
            f"第 {batch_no}/2 批：只審這些函式：{', '.join(fns)}\n\n",
        ) + usr_p
    return sys_p, usr_p, [rid for rid, _ in batch_reqs]


_MERGE_LIST_KEYS = ("missing_reqs", "flagged_reqs", "human_decision_reqs", "auto_fix_reqs")


def _merge_verdicts(parts: list[dict]) -> dict:
    """Two batches pass only if both pass; flagged / missing REQs are the union."""
    if len(parts) == 1:
        return parts[0]
    ok = all(p["ok"] for p in parts)
    merged = {
        "verdict": "PASS" if ok else "FLAG",
        "ok": ok,
        "invalid_flag": any(p.get("invalid_flag") for p in parts),
        "report": "\n\n".join(f"## Batch {i}/{len(parts)}\n{p['report']}" for i, p in enumerate(parts, 1)),
    }
    for key in _MERGE_LIST_KEYS:
        merged[key] = list(dict.fromkeys(r for p in parts for r in p.get(key) or []))
    return merged


def _resolve_auditor_backend(folder: Path) -> tuple[dict, bool, bool, str, str, dict[str, str]]:
    slot = zhiyi_config.get_slot("auditor", folder)
    use_command = command_backend.is_command_slot(slot)
    auditor_mode = str(slot.get("mode") or "").strip().lower()
    use_cloud = auditor_mode == "cloud" or (
        not auditor_mode and zhiyi_config.get_runtime_mode(folder) == "cloud" and bool(slot.get("url"))
    )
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
    return slot, use_command, use_cloud, chat_url, model_name, headers


class _Auditor:
    """One auditor backend (command / cloud / local Gemma) plus its token counts."""

    def __init__(self, folder: Path):
        (self.slot, self.use_command, self.use_cloud,
         self.chat_url, self.model_name, self.headers) = _resolve_auditor_backend(folder)
        self.tokens_in = self.tokens_out = 0

    @property
    def label(self) -> str:
        return f"command:{self.slot['command'][0]}" if self.use_command else self.model_name

    def call(self, sys_p: str, user_msg: str) -> str:
        if self.use_command:
            content, _ = command_backend.run_command_slot(self.slot, sys_p, user_msg, label="auditor")
            return content
        payload = {
            "model": self.model_name,
            "messages": [{"role": "system", "content": sys_p}, {"role": "user", "content": user_msg}],
            "temperature": 0.2,
            "max_tokens": 4096,
        }
        req = urllib.request.Request(self.chat_url, data=json.dumps(payload).encode("utf-8"), headers=self.headers)
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:  # nosec B310
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            raise ValueError(zhiyi_config.model_call_failed("auditor", self.chat_url, exc)) from exc
        if not self.use_cloud:
            gemma12b_zone.touch()
        u = data.get("usage") or {}
        self.tokens_in += int(u.get("prompt_tokens") or 0)
        self.tokens_out += int(u.get("completion_tokens") or 0)
        return (data["choices"][0]["message"].get("content") or "").strip()

    def audit(self, sys_p: str, usr_p: str, req_ids: list) -> dict:
        verdict = kp_audit_pack.parse_audit_verdict(self.call(sys_p, usr_p), req_ids=req_ids)
        if req_ids and (verdict.get("invalid_flag") or verdict.get("missing_reqs")):
            retry_note = (
                "\n\n[AUDIT RETRY REQUIREMENT]\n"
                "Your previous response skipped required REQ-<id> lines or emitted a vague FLAG without citing specific REQ-<id> numbers.\n"
                f"You MUST output one line `REQ-<id>: PASS - ...` or `REQ-<id>: FLAG - ...` for EVERY requirement ({', '.join(f'REQ-{r}' for r in req_ids)}), "
                "and end with a standalone `VERDICT: PASS` or `VERDICT: FLAG` line."
            )
            verdict = kp_audit_pack.parse_audit_verdict(self.call(sys_p, usr_p + retry_note), req_ids=req_ids)
        return verdict


def run_audit(folder_str: str, only_fns: list[str] | None = None) -> tuple[bool, str]:
    folder = Path(folder_str).expanduser().resolve()
    words_p = zhiyi_paths.find_spec(folder)
    design_p = zhiyi_paths.find_design(folder)
    if not words_p.is_file() or not design_p.is_file():
        raise ValueError(msg(
            "Missing spec.md/原話.md or design.md/設計.md: {}",
            "缺少 spec.md/原話.md 或 design.md/設計.md：{}",
        ).format(folder))
    only_list = list(dict.fromkeys(x.strip() for x in (only_fns or []) if x.strip()))
    inputs = _prepare_audit_inputs(folder, words_p, design_p, only_list)
    batches = _halve_if_large(only_list or list(_split_design_sections(inputs[2])[1]))
    lang = zhiyi_config.get_lang()
    auditor = _Auditor(folder)
    t0 = time.time()
    parts = [
        auditor.audit(*_batch_messages(folder, inputs, fns, (i if len(batches) > 1 else 0), only_list, lang))
        for i, fns in enumerate(batches, 1)
    ]
    verdict = _merge_verdicts(parts)
    elapsed = time.time() - t0
    detail = verdict["verdict"] + (f" (--only {','.join(only_list)})" if only_list else "")
    cost_log.record_usage(
        folder, role="auditor", model=auditor.label,
        prompt_tokens=auditor.tokens_in, completion_tokens=auditor.tokens_out, elapsed_s=elapsed,
        detail=detail + (f" [{len(batches)} batches]" if len(batches) > 1 else ""),
    )
    if not only_list or verdict["ok"]:
        _save_audit_baseline(folder, inputs[1], design_p.read_text(encoding="utf-8"), verdict)
    if verdict["ok"]:
        KP.record_audit_pass(folder, model=auditor.label)
    else:
        KP.clear_audit_pass(folder)
    summary = kp_audit_pack.format_audit_summary(
        folder.name, verdict, elapsed, unit_path=str(folder), lang=lang, only_fns=only_list or None,
    )
    report_name = "audit_report.md" if words_p.name == "spec.md" else "審查報告.md"
    (folder / report_name).write_text(summary + "\n", encoding="utf-8")
    return verdict["ok"], summary


def _parse_audit_argv(argv: list[str]) -> tuple[str, list[str]]:
    if not argv:
        raise ValueError(zhiyi_config.msg(
            "Usage: python3 -m zhiyi.pipeline.audit_kp <unit folder> [--only fn1,fn2]",
            "用法：python3 -m zhiyi.pipeline.audit_kp <單元資料夾> [--only fn1,fn2]",
        ))
    folder_arg = argv[0]
    only_raw: list[str] = []
    i = 1
    while i < len(argv):
        tok = argv[i]
        if tok == "--only" and i + 1 < len(argv):
            only_raw.append(argv[i + 1])
            i += 2
        elif tok.startswith("--only="):
            only_raw.append(tok.split("=", 1)[1])
            i += 1
        else:
            raise ValueError(msg(f"Unknown or incomplete option: {tok}", f"不認識或不完整的參數：{tok}"))
    if only_raw:
        only_fns = list(dict.fromkeys(x.strip() for chunk in only_raw for x in chunk.split(",") if x.strip()))
        if not only_fns:
            raise ValueError(msg("--only requires at least one function name", "--only 至少需要一個函式名稱"))
        return folder_arg, only_fns
    return folder_arg, []


def main() -> None:
    try:
        folder_arg, only_fns = _parse_audit_argv(sys.argv[1:])
        ok, summary = run_audit(folder_arg, only_fns=only_fns or None)
    except Exception as e:
        sys.exit(str(e))
    print(summary)
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
