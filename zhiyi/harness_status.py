STAGE_KEYS = ("kp1", "arch", "kp2a", "kp2b", "kp3", "kp4")
VALID_STATUSES = ("pending", "run", "pass", "wait", "fail")
ERROR_TABLE = {
    "doctor_env": ("ENV", "doctor_env", "zhiyi doctor"),
    "guard": ("GUARD", "guard_addon_block", "zhiyi product-review"),
    "kp1": ("MAINTAINER", "kp1_pending", "zhiyi check-prep"),
    "kp2b": ("ARCHITECT", "kp2b_flag", "zhiyi architect --only"),
    "kp3": ("ARCHITECT", "kp3_fail_stop", "zhiyi architect --only"),
}
DEFAULT_ERROR = ("ENV", "doctor_env", "zhiyi doctor")


def classify_error(stage_key, raw_error, source_ref):
    text = raw_error.strip() if isinstance(raw_error, str) else ""
    evidence = text
    if not text:
        headline = "unknown error"
    else:
        headline = text.splitlines()[0]
    owner, help_id, next_action = ERROR_TABLE.get(stage_key, DEFAULT_ERROR)
    return {
        "owner": owner,
        "headline": headline,
        "evidence": evidence,
        "next_action": next_action,
        "help_id": help_id,
        "source_ref": source_ref
    }


def build_unit_stages(raw_unit):
    unit = raw_unit if isinstance(raw_unit, dict) else {}
    stages = unit.get("stages") if isinstance(unit.get("stages"), dict) else {}
    result = []
    for key in STAGE_KEYS:
        st = stages.get(key) if isinstance(stages.get(key), dict) else {}
        status = st.get("status", "pending")
        if status not in VALID_STATUSES:
            status = "pending"
        raw_error = st.get("raw_error") or ""
        error = None
        if raw_error and str(raw_error).strip():
            source_ref = st.get("source_ref") or ""
            error = classify_error(key, raw_error, source_ref)
        result.append({
            "key": key,
            "status": status,
            "summary": st.get("summary") or "",
            "model_slot": st.get("model_slot") or "",
            "error": error
        })
    return result


def unit_overall(stages):
    statuses = [s["status"] for s in stages]
    if "fail" in statuses:
        return "fail"
    if "wait" in statuses:
        return "wait"
    if "run" in statuses:
        return "run"
    if statuses and all(s == "pass" for s in statuses):
        return "pass"
    return "pending"


def pick_focus_unit(units):
    if not units:
        return ""
    focus_statuses = ("fail", "wait", "run")
    for unit in units:
        if unit["overall"] in focus_statuses:
            return unit["name"]
    return units[-1]["name"]


def product_urgency(guard_status, units):
    overalls = [u["overall"] for u in units]
    if guard_status == "BLOCK" or "fail" in overalls:
        return 0
    if "wait" in overalls:
        return 1
    if guard_status == "FLAG" or "run" in overalls:
        return 2
    return 3


def summarize_product(raw_product):
    rp = raw_product if isinstance(raw_product, dict) else {}
    gs = rp.get("guard_status") or "OK"
    units = [{"name": u.get("name", ""), "lang": u.get("lang", "python"), "overall": unit_overall(s), "stages": s} for u in (rp.get("units") or []) for s in [build_unit_stages(u)]]
    all_st = [st for u in units for st in u["stages"]]
    return {"id": rp.get("id", ""), "name": rp.get("name", ""), "guard_status": gs, "units": units, "focus_unit": pick_focus_unit(units), "urgency": product_urgency(gs, units), "waiting_count": sum(st["status"] == "wait" for st in all_st) + (1 if gs == "BLOCK" else 0), "alert_count": int(rp.get("guard_alerts") or 0) + sum(st["status"] == "fail" for st in all_st)}


def rank_products(products):
    items = list(products or [])
    return sorted(items, key=lambda p: (p["urgency"], -p["alert_count"], -p["waiting_count"], p["name"]))
