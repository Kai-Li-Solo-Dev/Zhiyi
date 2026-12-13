import json


def extract_gear_signal(output):
    if not isinstance(output, str):
        return {"next_line": "", "human_decision": False}
    human_decision = "[HUMAN_DECISION]" in output
    next_line = ""
    for line in reversed(output.splitlines()):
        stripped = line.strip()
        if stripped.startswith("Next:"):
            next_line = stripped[len("Next:"):].strip()
            break
    return {"next_line": next_line, "human_decision": human_decision}


def build_gear_block_result(unit_rel, cmd_name, llm, brief, human_decision, gear_next, lines):
    owner = "MAINTAINER" if (cmd_name == "check-prep" or bool(human_decision)) else "ARCHITECT"
    headline = f"Stopped fail-closed at `{cmd_name}` ([HUMAN_DECISION])" if bool(human_decision) else f"Stopped fail-closed at `{cmd_name}`"
    code = "GEAR_" + cmd_name.upper().replace("-", "_")
    out_lines = list(lines) + [f"  ✗ {cmd_name:<14} [{llm:<13}] -> BLOCKED"]
    next_cmd = gear_next if (isinstance(gear_next, str) and gear_next) else f"zhiyi status {unit_rel}"
    return {"command": "run", "target": unit_rel, "passed": False, "exit_code": 1, "owner": owner, "llm": llm, "headline": headline, "lines": out_lines, "errors": [{"code": code, "message": brief}], "next": next_cmd}


def _format_verify_steps(step_results):
    lines = []
    errors = []
    for step in step_results:
        label = step.get("label", "")
        ok = bool(step.get("ok"))
        brief = step.get("brief", "")
        mark = "✓" if ok else "✗"
        lines.append(f"  {mark} [zero-LLM] {label:<14} -> {brief}")
        if not ok:
            errors.append({"code": "STEP_" + label.upper().replace(" ", "_").replace("-", "_"), "message": brief})
    return {"lines": lines, "errors": errors}


def build_verify_result(repo_name, target_arg, step_results, no_llm):
    fmt = _format_verify_steps(step_results)
    lines = fmt["lines"]
    errors = fmt["errors"]
    all_ok = len(errors) == 0
    if all_ok:
        exit_code, owner, headline, next_cmd = 0, "", "All zero-LLM checks passed", f"zhiyi gate diff {target_arg}"
    else:
        exit_code, owner, headline, next_cmd = 1, "MAINTAINER", "Blocked by deterministic pre-PR check(s)", f"zhiyi check-repo {target_arg}"
    if no_llm:
        llm, blind_spots = "zero-LLM", ["semantic cross-file diff review skipped (--no-llm)"]
    else:
        llm, blind_spots = "mixed", []
    return {"command": "verify", "target": repo_name, "passed": all_ok, "exit_code": exit_code, "owner": owner, "llm": llm, "headline": headline, "lines": lines, "errors": errors, "blind_spots": blind_spots, "next": next_cmd}


def build_setup_result(preset, cfg_path, roles, gate_on, doctor_ok):
    doc_summary = "PASS" if doctor_ok else "WARN/FAIL (run `zhiyi doctor`)"
    gate_line = f"enabled ({preset})" if gate_on else "skipped"
    lines = [f"  Config file : {cfg_path}", f"  Core roles  : architect, auditor, builder -> {preset}", f"  Overall gate: {gate_line}", f"  Doctor check: {doc_summary}"]
    next_cmd = "zhiyi status ." if doctor_ok else "zhiyi doctor"
    return {"command": "setup", "target": preset, "passed": True, "exit_code": 0, "llm": "zero-LLM", "headline": f"Wrote {len(roles)} role slot(s) into zhiyi.toml", "lines": lines, "next": next_cmd}


def format_dry_run_plan(command, target, lines, next_cmd, as_json):
    if as_json:
        return json.dumps({"command": command, "target": target, "passed": True, "exit_code": 0, "owner": None, "llm": "zero-LLM", "headline": "DRY-RUN plan (no actions executed)", "errors": [], "blind_spots": ["dry-run: no actions executed"], "report_path": None, "next": next_cmd or None}, indent=2, ensure_ascii=False)
    return "\n".join([f"[PLAN] {command} {target} [dry-run]", *lines, f"Next: {next_cmd}"])
