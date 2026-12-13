"""Thin I/O command handlers powered by Zhiyi-built cli_contract_core and cli_status_core."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

from zhiyi import config as zhiyi_config
from zhiyi import doctor as zhiyi_doctor
from zhiyi import models as zhiyi_models
from zhiyi import status_io
from zhiyi.cli import cli_contract_core as CC
from zhiyi.cli import cli_status_core as CS
from zhiyi.cli import cli_verify_core as CV

GATE_COMMANDS = frozenset({"check-prep", "check-design", "audit", "precheck", "build-unit", "build"})
VALUE_FLAGS = {
    "setup": ["--preset", "--gate", "--lang", "--config", "--model", "--url"],
    "run": ["--stop-after"],
}
V2_COMMANDS = ("setup", "run", "verify")


def _detect_gpus() -> list[str]:
    if not shutil.which("nvidia-smi"):
        return []
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            text=True, timeout=3,
        )
        return [ln.strip() for ln in out.splitlines() if ln.strip()]
    except Exception:
        return []


def _detect_local_ports() -> list[str]:
    found: list[str] = []
    for port, label in ((11434, "ollama"), (8011, "llama-server"), (8080, "llama-server"), (8789, "local-proxy")):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.15)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                found.append(f"127.0.0.1:{port} ({label})")
    return found


def _detect_env() -> dict[str, list[str]]:
    clis = [t for t in ("claude", "gemini", "codex", "ollama") if shutil.which(t)]
    keys = [k for k in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY") if os.environ.get(k)]
    return {"cli_tools": clis, "api_keys": keys, "gpus": _detect_gpus(), "local_ports": _detect_local_ports()}


def _stage_glyph(status: str) -> str:
    return {"pass": "✓", "fail": "✗", "wait": "!", "run": "…", "pending": "·"}.get(status, "·")


def _git_uncommitted(repo: Path) -> int:
    try:
        out = subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain"], text=True, timeout=5)
        return sum(1 for ln in out.splitlines() if ln.strip())
    except Exception:
        return 0


def _unit_summary_result(unit_dir: Path, repo: Path) -> dict[str, Any]:
    unit_rel = str(unit_dir.relative_to(repo))
    prod = status_io._scan_product(repo)
    unit_obj = next((u for u in prod.get("units", []) if u["name"] == unit_dir.name), None)
    stages = unit_obj.get("stages", []) if unit_obj else []
    runs = status_io.read_unit_runs(unit_dir)
    ticks = " ".join(f"{s['key'].upper()}{_stage_glyph(s['status'])}" for s in stages)
    lines = [f"  Pipeline : {ticks}  (lang={unit_obj.get('lang', '?')}, overall={unit_obj.get('overall', '?')})"] if unit_obj else []
    if runs:
        lines.append(f"  Functions ({len(runs)}/20):")
        for fn, info in runs.items():
            mark = "✓" if info["passed"] else "✗"
            warn = "  [!] drift signal (high retries)" if info["drift"] else ""
            lines.append(f"    {mark} {fn:<24} sent {info['sent']}x{warn}")
    next_cmd = CS.compute_next_command(unit_rel, stages)
    return {
        "command": "status", "target": unit_rel, "passed": True, "exit_code": 0,
        "llm": "zero-LLM", "lines": lines, "next": next_cmd,
    }


def _repo_summary_result(repo: Path) -> dict[str, Any]:
    prod = status_io._scan_product(repo)
    uncommitted = _git_uncommitted(repo)
    lines = [f"  Repo  : {prod.get('name', repo.name)} | guard={prod.get('guard_status', '?')} | uncommitted={uncommitted}", "  Units :"]
    first_todo = ""
    for u in prod.get("units", []):
        ticks = " ".join(f"{s['key'].upper()}{_stage_glyph(s['status'])}" for s in u.get("stages", []))
        runs = status_io.read_unit_runs(status_io.find_unit_dir(repo, u["name"]))
        high = [f"{fn}({info['sent']}x)" for fn, info in runs.items() if info["drift"]]
        drift = f"  [drift: {', '.join(high)}]" if high else ""
        lines.append(f"    - {u['name']:<20} ({u['lang']:<6})  {ticks}{drift}")
        if not first_todo and u.get("overall") != "pass":
            first_todo = u["name"]
    if first_todo:
        first_rel = str(status_io.find_unit_dir(repo, first_todo).relative_to(repo))
        next_cmd = f"zhiyi status {first_rel}"
    else:
        next_cmd = "zhiyi verify ."
    return {
        "command": "status", "target": prod.get("name", repo.name), "passed": True, "exit_code": 0,
        "llm": "zero-LLM", "headline": f"{len(prod.get('units', []))} units tracked (use `--json` for full payload)",
        "lines": lines, "next": next_cmd,
    }


def run_status_summary(target_str: str, as_json: bool) -> tuple[str, int]:
    target = Path(target_str).resolve() if target_str else Path.cwd().resolve()
    if not target.exists():
        res = {"command": "status", "target": target_str, "passed": False, "exit_code": 2, "owner": "ENV",
               "errors": [{"code": "PATH_NOT_FOUND", "message": f"Path does not exist: {target}"}]}
        return CC.render_result(res, as_json), 2
    if (target / "spec.md").is_file() or (target / "原話.md").is_file():
        res = _unit_summary_result(target, target.parent.parent)
    else:
        res = _repo_summary_result(target)
    norm = CC.normalize_result(res)
    return CC.render_result(norm, as_json), norm["exit_code"]


def _apply_setup_config(preset: str, flags: dict[str, Any], as_json: bool) -> tuple[str, int]:
    gate_on = flags.get("gate", "on") != "off"
    cfg_path = Path(flags["config"]).expanduser().resolve() if flags.get("config") else zhiyi_models.target_config_path()
    try:
        slot = zhiyi_models.build_slot({"preset": preset, "model": flags.get("model"), "url": flags.get("url")})
    except ValueError as exc:
        res = {"command": "setup", "passed": False, "exit_code": 2, "owner": "ENV",
               "errors": [{"code": "INVALID_PRESET", "message": str(exc)}],
               "next": "zhiyi models"}
        return CC.render_result(res, as_json), 2

    roles = list(zhiyi_models.ROLES) + (["gate"] if gate_on else [])
    if flags.get("dry_run"):
        lines = [
            f"  [DRY-RUN] Would write {cfg_path}",
            f"  Roles: {', '.join(roles)} -> {preset}",
        ]
        if as_json:
            res = {"command": "setup", "passed": True, "exit_code": 0, "llm": "zero-LLM",
                   "headline": "DRY-RUN setup plan (nothing written)", "lines": lines,
                   "blind_spots": ["dry-run: zhiyi.toml not modified"], "next": f"zhiyi setup --preset {preset}"}
            return CC.render_result(res, True), 0
        return "\n".join([f"[PLAN] setup {preset} [dry-run]", *lines, f"Next: zhiyi setup --preset {preset}"]), 0

    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    zhiyi_models.write_slots(cfg_path, {r: slot for r in roles})
    if flags.get("lang"):
        zhiyi_config.set_lang(str(flags["lang"]), target_path=cfg_path)
    doc = zhiyi_doctor.run_doctor()
    doc_summary = "PASS" if doc.get("ok") else "WARN/FAIL (run `zhiyi doctor`)"
    lines = [
        f"  Config file : {cfg_path}",
        f"  Core roles  : architect, auditor, builder -> {preset}",
        f"  Overall gate: {'enabled (' + preset + ')' if gate_on else 'skipped'}",
        f"  Doctor check: {doc_summary}",
    ]
    next_cmd = "zhiyi status ." if doc.get("ok") else "zhiyi doctor"
    res = {"command": "setup", "target": preset, "passed": True, "exit_code": 0, "llm": "zero-LLM",
           "headline": f"Wrote {len(roles)} role slot(s) into {cfg_path.name}",
           "lines": lines, "next": next_cmd}
    return CC.render_result(res, as_json), 0


def run_setup_command(parsed: dict[str, Any]) -> tuple[str, int]:
    flags = parsed.get("flags", {})
    as_json = bool(flags.get("json"))
    preset = str(flags.get("preset", ""))
    if preset:
        return _apply_setup_config(preset, flags, as_json)
    env = _detect_env()
    rec = "ollama" if (env["gpus"] or env["local_ports"]) else "claude-cli"
    lines = [
        f"  Detected CLIs  : {', '.join(env['cli_tools']) or 'none'}",
        f"  Detected GPUs  : {' | '.join(env['gpus']) or 'none'}",
        f"  Local endpoints: {', '.join(env['local_ports']) or 'none'}",
        "  Path A (local AI) : connect local GPU/endpoint + optional cloud fallback",
        "  Path B (cloud)    : all roles on one provider (claude-cli | gemini-cli | codex-cli | deepseek)",
        "  Overall Auditor (`gate`): checks whole map (`gate map`) & cross-file diff (`gate diff`) with a cold read-only model.",
    ]
    res = {"command": "setup", "passed": True, "exit_code": 0, "llm": "zero-LLM",
           "headline": "Setup guide (pass `--preset <name> --gate on|off` to write zhiyi.toml)",
           "lines": lines, "next": f"zhiyi setup --preset {rec} --gate on"}
    return CC.render_result(res, as_json), 0


def _exec_gear_streaming(cmd_name: str, unit_dir: Path) -> tuple[int, str, str]:
    """Run a single gear subprocess, streaming live progress to stderr."""
    print(f">>> [zhiyi run] {cmd_name} {unit_dir.name}", file=sys.stderr, flush=True)
    proc = subprocess.Popen(
        [sys.executable, "-m", "zhiyi.cli.main", cmd_name, str(unit_dir)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    captured: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        sys.stderr.write(line)
        sys.stderr.flush()
        captured.append(line.rstrip("\n"))
    proc.wait()
    next_line = ""
    for ln in reversed(captured):
        if ln.strip().startswith("Next:"):
            next_line = ln.strip().removeprefix("Next:").strip()
            break
    return proc.returncode, "\n".join(captured), next_line


def _execute_gear_plan(unit_dir: Path, unit_rel: str, plan: dict[str, Any], as_json: bool) -> tuple[str, int]:
    lines: list[str] = []
    for step in plan["steps"]:
        cmd_name = step["command"]
        if step["action"] == "skip":
            lines.append(f"  ✓ {cmd_name:<14} [{step['llm']:<13}] -> skip (already passed)")
            continue
        code, output, gear_next = _exec_gear_streaming(cmd_name, unit_dir)
        human_stop = "[HUMAN_DECISION]" in output
        if code != 0 or human_stop:
            brief = CV.summarize_subcmd_output(output, "")
            owner = "MAINTAINER" if (cmd_name == "check-prep" or human_stop) else "ARCHITECT"
            lines.append(f"  ✗ {cmd_name:<14} [{step['llm']:<13}] -> BLOCKED")
            res = {
                "command": "run", "target": unit_rel, "passed": False, "exit_code": 1,
                "owner": owner, "llm": step["llm"],
                "headline": f"Stopped fail-closed at `{cmd_name}`" + (" ([HUMAN_DECISION])" if human_stop else ""),
                "lines": lines, "errors": [{"code": f"GEAR_{cmd_name.upper().replace('-', '_')}", "message": brief}],
                "next": gear_next or f"zhiyi status {unit_rel}",
            }
            return CC.render_result(res, as_json), 1
        lines.append(f"  ✓ {cmd_name:<14} [{step['llm']:<13}] -> passed")
    headline = f"Paused before `{plan['paused_before']}`" if plan["paused_before"] else "All planned gears passed"
    res = {"command": "run", "target": unit_rel, "passed": True, "exit_code": 0, "llm": "mixed",
           "headline": headline, "lines": lines, "next": plan["next_cmd"]}
    return CC.render_result(res, as_json), 0


def run_gear_plan_command(parsed: dict[str, Any]) -> tuple[str, int]:
    flags = parsed.get("flags", {})
    as_json = bool(flags.get("json"))
    pos = parsed.get("positionals", [])
    if not pos:
        res = {"command": "run", "passed": False, "exit_code": 2, "owner": "ENV",
               "errors": [{"code": "MISSING_ARG", "message": "Expected <unit_dir>, e.g. `zhiyi run units/scope_core`"}],
               "next": "zhiyi status ."}
        return CC.render_result(res, as_json), 2
    unit_dir = Path(pos[0]).resolve()
    if not unit_dir.is_dir():
        res = {"command": "run", "target": pos[0], "passed": False, "exit_code": 2, "owner": "ENV",
               "errors": [{"code": "PATH_NOT_FOUND", "message": f"Unit directory not found: {unit_dir}"}]}
        return CC.render_result(res, as_json), 2
    repo = unit_dir.parent.parent
    unit_rel = str(unit_dir.relative_to(repo))
    prod = status_io._scan_product(repo)
    unit_obj = next((u for u in prod.get("units", []) if u["name"] == unit_dir.name), None)
    stages = unit_obj.get("stages", []) if unit_obj else []
    plan = CS.plan_gear_run(unit_rel, stages, str(flags.get("stop_after", "")))
    if flags.get("dry_run"):
        lines = [f"    {_stage_glyph(s['status'])} {s['command']:<14} [{s['llm']:<13}] -> {s['action']}" + ("  <-- pause" if s["pause"] else "") for s in plan["steps"]]
        if as_json:
            res = {"command": "run", "target": unit_rel, "passed": True, "exit_code": 0, "llm": "mixed",
                   "headline": "DRY-RUN gear plan (no gears executed)", "lines": lines,
                   "blind_spots": ["dry-run: no gears executed"], "next": plan["next_cmd"]}
            return CC.render_result(res, True), 0
        return "\n".join([f"[PLAN] run {unit_rel} [dry-run]", *lines, f"Next: {plan['next_cmd']}"]), 0
    return _execute_gear_plan(unit_dir, unit_rel, plan, as_json)


def _run_verify_step(label: str, cmd: list[str]) -> tuple[bool, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    brief = CV.summarize_subcmd_output(proc.stdout, proc.stderr)
    return proc.returncode == 0, brief


def _verify_dry_run(repo: Path, target_arg: str, no_llm: bool, stamp: bool, as_json: bool) -> tuple[str, int]:
    lines = [
        f"  [DRY-RUN] Would run against {target_arg}:",
        "    Step 1 [zero-LLM] scope check",
        "    Step 2 [zero-LLM] check-repo (complexity_ratchet, zhiyienv, zhiyilink)",
        "    Step 3 [zero-LLM] audit-product (cross-unit contracts & E2E coverage)",
        f"    Step 4 [LLM:gate] gate diff -> {'SKIPPED (--no-llm)' if no_llm else 'READY'}",
    ]
    if stamp:
        lines.append("    Step 5 [zero-LLM] product-review stamp -> ENABLED")
    next_cmd = f"zhiyi verify {target_arg} --no-llm" if no_llm else f"zhiyi verify {target_arg}"
    if as_json:
        res = {"command": "verify", "target": repo.name, "passed": True, "exit_code": 0,
               "llm": "zero-LLM", "headline": "DRY-RUN plan (no checks executed)",
               "lines": lines, "blind_spots": ["dry-run: no checks executed"], "next": next_cmd}
        return CC.render_result(res, as_json=True), 0
    return "\n".join([f"[PLAN] verify {repo.name} [dry-run]", *lines, f"Next: {next_cmd}"]), 0


def run_verify_command(parsed: dict[str, Any]) -> tuple[str, int]:
    flags = parsed.get("flags", {})
    as_json = bool(flags.get("json"))
    no_llm = bool(flags.get("no_llm"))
    stamp = bool(flags.get("stamp"))
    pos = parsed.get("positionals", [])
    target_arg = pos[0] if pos else "."
    repo = Path(target_arg).resolve()
    if flags.get("dry_run"):
        return _verify_dry_run(repo, target_arg, no_llm, stamp, as_json)

    base_cmd = [sys.executable, "-m", "zhiyi.cli.main"]
    steps = [
        ("scope check", [*base_cmd, "scope", "check", "--repo", str(repo)]),
        ("check-repo", [*base_cmd, "check-repo", str(repo)]),
        ("audit-product", [*base_cmd, "audit-product", str(repo)]),
    ]
    lines: list[str] = []
    errors: list[dict[str, str]] = []
    all_ok = True
    for label, cmd in steps:
        ok, brief = _run_verify_step(label, cmd)
        lines.append(f"  {'✓' if ok else '✗'} [zero-LLM] {label:<14} -> {brief}")
        if not ok:
            all_ok = False
            code = "STEP_" + label.upper().replace(" ", "_").replace("-", "_")
            errors.append({"code": code, "message": brief})
    blind = ["semantic cross-file diff review skipped (--no-llm)"] if no_llm else []
    next_cmd = f"zhiyi check-repo {target_arg}" if not all_ok else f"zhiyi gate diff {target_arg}"
    res = {
        "command": "verify", "target": repo.name, "passed": all_ok,
        "exit_code": 0 if all_ok else 1, "owner": "" if all_ok else "MAINTAINER",
        "llm": "zero-LLM" if no_llm else "mixed",
        "headline": "All zero-LLM checks passed" if all_ok else "Blocked by deterministic pre-PR check(s)",
        "lines": lines, "errors": errors, "blind_spots": blind, "next": next_cmd,
    }
    return CC.render_result(res, as_json), (0 if all_ok else 1)


def render_gate_json(cmd: str, target: str, ok: bool, output: str, owner: str = "") -> tuple[str, int]:
    errs = [] if ok else [{"code": "GATE_BLOCKED", "message": output.splitlines()[0] if output else "Gate blocked"}]
    res = {
        "command": cmd, "target": target, "passed": ok, "exit_code": 0 if ok else 1,
        "owner": owner, "llm": "LLM" if cmd in ("audit", "build-unit") else "zero-LLM",
        "headline": output.splitlines()[0] if output else "", "errors": errs,
    }
    return CC.render_result(res, as_json=True), (0 if ok else 1)


def dispatch_v2(argv: list[str]) -> tuple[str, int] | None:
    if not argv or argv[0] not in V2_COMMANDS:
        return None
    parsed = CC.parse_cli_argv(argv, list(V2_COMMANDS), VALUE_FLAGS)
    if parsed["action"] == "help":
        return f"Usage: zhiyi {parsed['command']} [args...] [--json]", 0
    if not parsed["ok"]:
        res = {"command": parsed["command"], "passed": False, "exit_code": 2, "owner": "ENV",
               "errors": [{"code": "USAGE_ERROR", "message": parsed["error"]}]}
        return CC.render_result(res, "--json" in argv), 2
    cmd = parsed["command"]
    if cmd == "setup":
        return run_setup_command(parsed)
    if cmd == "run":
        return run_gear_plan_command(parsed)
    return run_verify_command(parsed)
