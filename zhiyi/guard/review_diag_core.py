import json


def check_method(report):
    if report.get("方式") == "實跑":
        return {"ok": True, "issue": "", "patch": {}}
    if report.get("method") == "real_run":
        return {"ok": True, "issue": "", "patch": {}}
    if report.get("method") == "實跑":
        return {"ok": False, "issue": 'method="實跑" (mixed EN key + ZH value; expected "real_run")', "patch": {"method": "real_run"}}
    if report.get("方式") == "real_run":
        return {"ok": False, "issue": '方式="real_run" (mixed ZH key + EN value; expected "實跑")', "patch": {"方式": "實跑"}}
    key = {True: "方式", False: "method"}["方式" in report]
    expected = {True: "實跑", False: "real_run"}[key == "方式"]
    return {"ok": False, "issue": f"{key}={report.get(key)!r} (expected {expected!r})", "patch": {key: expected}}


def _format_side(items):
    if len(items) <= 8:
        return ", ".join(items)
    return ", ".join(items[:8]) + f" (+{len(items) - 8} more)"


def _format_detail(missing, extra):
    parts = []
    if missing:
        parts.append("missing: " + _format_side(missing))
    if extra:
        parts.append("extra: " + _format_side(extra))
    return " | ".join(parts)


def check_files(cur_files, staged_files, label):
    staged = sorted(staged_files)
    if not staged:
        return {"ok": False, "issue": "no staged changes to review", "missing": [], "extra": [], "detail": ""}
    if not isinstance(cur_files, list):
        return {"ok": False, "issue": f"{label} is missing or not a list", "missing": staged, "extra": [], "detail": f"missing ({len(staged)} staged file(s))"}
    if cur_files == staged:
        return {"ok": True, "issue": "", "missing": [], "extra": [], "detail": ""}
    if sorted(cur_files) == staged:
        return {"ok": False, "issue": f"{label} is not sorted alphabetically", "missing": [], "extra": [], "detail": "sort the file list alphabetically"}
    missing = sorted(set(staged) - set(cur_files))
    extra = sorted(set(cur_files) - set(staged))
    detail = _format_detail(missing, extra)
    return {"ok": False, "issue": f"{label} does not match staged changes", "missing": missing, "extra": extra, "detail": detail}


def _check_unit(sr, expected_unit):
    key = "單元" if "單元" in sr else "unit"
    val = sr.get(key)
    if val == expected_unit:
        return {"ok": True, "issue": "", "key": key, "value": expected_unit}
    return {"ok": False, "issue": f"{key}={val!r} (expected {expected_unit!r})", "key": key, "value": expected_unit}


def _check_reason(sr):
    key = "歸屬理由" if "歸屬理由" in sr else "reason"
    val = sr.get(key)
    ok = isinstance(val, str) and val.strip() != ""
    if ok:
        return {"ok": True, "issue": "", "key": key, "value": ""}
    return {"ok": False, "issue": f"{key} is missing or empty", "key": key, "value": ""}


def _resolve_sr(report):
    sr_key = "結構驗證" if "結構驗證" in report else "structure_review"
    sr = report.get(sr_key)
    if not isinstance(sr, dict):
        sr = {}
    return {"sr_key": sr_key, "sr": sr}


def _truncate_display(patch, sr_key):
    out = {}
    for k, v in patch.items():
        if k == sr_key and isinstance(v, dict):
            inner = dict(v)
            cf = inner.get("changed_files")
            if isinstance(cf, list) and len(cf) > 10:
                inner["changed_files"] = cf[:10] + ["..."]
            out[k] = inner
        else:
            out[k] = v
    return out


def _build_message(report_path, path_note, issues, detail, display_patch):
    lines = []
    if path_note:
        lines.append(f"Where : {report_path} ({path_note})")
    else:
        lines.append(f"Where : {report_path}")
    lines.append(f"Why   : {'; '.join(issues)}")
    if detail:
        lines.append(f"How   : {detail}")
    if display_patch:
        lines.append(f"Patch :\n{json.dumps(display_patch, ensure_ascii=False, indent=2)}")
    return "\n".join(lines)


def diagnose_review(report_path, path_note, report, staged_files, expected_unit):
    r = _resolve_sr(report)
    sr_key = r["sr_key"]
    sr = r["sr"]
    method_res = check_method(report)
    unit_res = _check_unit(sr, expected_unit)
    reason_res = _check_reason(sr)
    cf_key = {True: "變更檔案", False: "changed_files"}["變更檔案" in sr]
    files_res = check_files(sr.get(cf_key), staged_files, cf_key)
    issues = list(filter(None, [method_res["issue"], unit_res["issue"], reason_res["issue"], files_res["issue"]]))
    if not issues:
        return {"ok": True, "issues": [], "missing": [], "extra": [], "patch": {}, "message": ""}
    nested = {}
    for x in (unit_res, reason_res):
        if not x["ok"]:
            nested[x["key"]] = x["value"]
    if not files_res["ok"]:
        nested[cf_key] = sorted(staged_files)
    patch = dict(method_res["patch"])
    if nested:
        patch[sr_key] = nested
    display = _truncate_display(patch, sr_key)
    message = _build_message(report_path, path_note, issues, files_res["detail"], display)
    return {"ok": False, "issues": issues, "missing": files_res["missing"], "extra": files_res["extra"], "patch": patch, "message": message}
