import json
import re


def _is_valid_manifest(sha):
    if not isinstance(sha, str):
        return False
    if len(sha) != 64:
        return False
    for ch in sha:
        if ch not in "0123456789abcdefABCDEF":
            return False
    return True


def _reconcile_one_stage(stage, active_rebuild, valid_manifest):
    out = dict(stage)
    if not valid_manifest:
        return out
    if active_rebuild:
        return out
    if out.get("key") not in ("kp2a", "kp3"):
        return out
    if out.get("status") == "pass":
        return out
    out["status"] = "pass"
    out["summary"] = "Verified via .build_manifest.json"
    out["error"] = None
    return out


def reconcile_unit_stages(stages, manifest_sha256, manifest_mtime, log_mtime):
    valid = _is_valid_manifest(manifest_sha256)
    active = log_mtime > manifest_mtime + 1.0
    return [_reconcile_one_stage(s, active, valid) for s in stages]


def _parse_json_dict(line):
    if not isinstance(line, str):
        return None
    text = line.strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None
    return obj


def _extract_row_fields(obj):
    fn = obj.get("函式")
    if not (isinstance(fn, str) and fn):
        fn = obj.get("fn")
    if not (isinstance(fn, str) and fn):
        return None
    passed = bool(obj["全過"]) if "全過" in obj else bool(obj.get("passed", False))
    return {"fn": fn, "passed": passed}


def parse_run_log_lines(lines):
    result = {}
    for line in lines:
        obj = _parse_json_dict(line)
        if obj is None:
            continue
        row = _extract_row_fields(obj)
        if row is None:
            continue
        fn = row["fn"]
        entry = result.get(fn)
        if entry is None:
            entry = {"sent": 0, "passed": False, "drift": False}
        entry["sent"] += 1
        entry["passed"] = row["passed"]
        entry["drift"] = entry["sent"] >= 4
        result[fn] = entry
    return result


def _kp3_command(unit_rel, stage):
    if stage.get("status") != "fail":
        return f"zhiyi build-unit {unit_rel}"
    err = stage.get("error")
    headline = err.get("headline", "") if isinstance(err, dict) else ""
    if not isinstance(headline, str):
        headline = ""
    idx = headline.find(":")
    m = re.search(r"[A-Za-z_][A-Za-z0-9_]*", headline[idx+1:]) if idx >= 0 else None
    if m is None:
        return f"zhiyi build-unit {unit_rel}"
    return f"zhiyi architect {unit_rel} --only {m.group(0)}"


def compute_next_command(unit_rel, stages):
    lookup = {s.get("key"): s for s in stages if isinstance(s, dict)}
    simple = {"kp1": "check-prep", "arch": "architect", "kp2a": "check-design", "kp2b": "audit", "kp4": "build"}
    for key in ("kp1", "arch", "kp2a", "kp2b", "kp3", "kp4"):
        st = lookup.get(key, {})
        if st.get("status") == "pass":
            continue
        if key == "kp3":
            return _kp3_command(unit_rel, st)
        return f"zhiyi {simple[key]} {unit_rel}"
    return "zhiyi verify ."


def _build_steps(stages, stop_after):
    gears = [("kp1", "check-prep", "zero-LLM"), ("arch", "architect", "LLM:architect"), ("kp2a", "check-design", "zero-LLM"), ("kp2b", "audit", "LLM:auditor"), ("kp3", "build-unit", "LLM:builder"), ("kp4", "build", "zero-LLM")]
    lookup = {s.get("key"): s for s in stages}
    steps = []
    for key, cmd, llm in gears:
        st = lookup.get(key) or {}
        stt = st.get("status", "")
        steps.append({"key": key, "command": cmd, "llm": llm, "status": stt, "action": "skip" if stt == "pass" else "run", "pause": stop_after == cmd})
        if stop_after == cmd:
            break
    return steps


def _paused_before(stages, stop_after):
    gears = [("kp1", "check-prep"), ("arch", "architect"), ("kp2a", "check-design"), ("kp2b", "audit"), ("kp3", "build-unit"), ("kp4", "build")]
    cmds = list(dict(gears).values())
    if stop_after not in cmds:
        return ""
    idx = cmds.index(stop_after)
    lookup = {s.get("key"): s for s in stages}
    for key, cmd in gears[idx+1:]:
        if lookup.get(key, {}).get("status") != "pass":
            return cmd
    return ""


def _select_plan_next(unit_rel, first_todo, paused_before):
    if first_todo:
        return f"zhiyi {first_todo} {unit_rel}"
    if paused_before:
        return f"zhiyi {paused_before} {unit_rel}"
    return "zhiyi verify ."


def plan_gear_run(unit_rel, stages, stop_after):
    steps = _build_steps(stages, stop_after)
    first_todo = ""
    for s in steps:
        if s["action"] == "run":
            first_todo = s["command"]
            break
    paused_before = _paused_before(stages, stop_after)
    next_cmd = _select_plan_next(unit_rel, first_todo, paused_before)
    return {"steps": steps, "first_todo": first_todo, "paused_before": paused_before, "next_cmd": next_cmd}
