"""Thin I/O command handlers powered by Zhiyi-built pure cores (cli_*_core)."""
from __future__ import annotations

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
from zhiyi.cli import cli_v2_format_core as CF
from zhiyi.cli import cli_verify_core as CV

GATE_COMMANDS = frozenset({"check-prep", "check-design", "audit", "precheck", "build-unit", "build"})
VALUE_FLAGS = {
    "setup": ["--preset", "--gate", "--lang", "--config", "--model", "--url"],
    "run": ["--stop-after"],
}
V2_COMMANDS = ("setup", "run", "verify")
_GLYPHS = {"pass": "✓", "fail": "✗", "wait": "!", "run": "…", "pending": "·"}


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
    return _GLYPHS.get(status, "·")


def _git_uncommitted(repo: Path) -> int:
    try:
        out = subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain"], text=True, timeout=5)
        return sum(1 for ln in out.splitlines() if ln.strip())
    except Exception:
        return 0


def _format_fn_lines(runs: dict[str, dict[str, Any]]) -> list[str]:
    if not runs:
        return []
    out = [f"  Functions ({len(runs)}/20):"]
    for fn, info in runs.items():
        mark = "✓" if info["passed"] else "✗"
        warn = "  [!] drift signal (high retries)" if info["drift"] else ""
        out.append(f"    {mark} {fn:<24} sent {info['sent']}x{warn}")
    return out


def _unit_summary_result(unit_dir: Path, repo: Path) -> dict[str, Any]:
    unit_rel = str(unit_dir.relative_to(repo))
    prod = status_io._scan_product(repo)
    unit_obj = next((u for u in prod.get("units", []) if u["name"] == unit_dir.name), {})
    stages = unit_obj.get("stages", [])
    ticks = " ".join(f"{s['key'].upper()}{_stage_glyph(s['status'])}" for s in stages)
    lines = [f"  Pipeline : {ticks}  (lang={unit_obj.get('lang', '?')}, overall={unit_obj.get('overall', '?')})"]
    lines.extend(_format_fn_lines(status_io.read_unit_runs(unit_dir)))
    return {
        "command": "status", "target": unit_rel, "passed": True, "exit_code": 0,
        "llm": "zero-LLM", "lines": lines, "next": CS.compute_next_command(unit_rel, stages),
    }


def _format_unit_row(repo: Path, unit: dict[str, Any]) -> str:
    ticks = " ".join(f"{s['key'].upper()}{_stage_glyph(s['status'])}" for s in unit.get("stages", []))
    runs = status_io.read_unit_runs(status_io.find_unit_dir(repo, unit["name"]))
    high = [f"{fn}({info['sent']}x)" for fn, info in runs.items() if info["drift"]]
    drift = f"  [drift: {', '.join(high)}]" if high else ""
    return f"    - {unit['name']:<20} ({unit['lang']:<6})  {ticks}{drift}"


def _repo_summary_result(repo: Path) -> dict[str, Any]:
    prod = status_io._scan_product(repo)
    units = prod.get("units", [])
    lines = [f"  Repo  : {prod.get('name', repo.name)} | guard={prod.get('guard_status', '?')} | uncommitted={_git_uncommitted(repo)}", "  Units :"]
    lines.extend(_format_unit_row(repo, u) for u in units)
    first_todo = next((u["name"] for u in units if u.get("overall") != "pass"), "")
    next_cmd = f"zhiyi status {status_io.find_unit_dir(repo, first_todo).relative_to(repo)}" if first_todo else "zhiyi verify ."
    return {
        "command": "status", "target": prod.get("name", repo.name), "passed": True, "exit_code": 0,
        "llm": "zero-LLM", "headline": f"{len(units)} units tracked (use `--json` for full payload)",
        "lines": lines, "next": next_cmd,
    }


def run_status_summary(target_str: str, as_json: bool) -> tuple[str, int]:
    target = Path(target_str).resolve() if target_str else Path.cwd().resolve()
    if not target.exists():
        res = {"command": "status", "target": target_str, "passed": False, "exit_code": 2, "owner": "ENV",
               "errors": [{"code": "PATH_NOT_FOUND", "message": f"Path does not exist: {target}"}]}
        return CC.render_result(res, as_json), 2
    is_unit = (target / "spec.md").is_file() or (target / "原話.md").is_file()
    res = _unit_summary_result(target, target.parent.parent) if is_unit else _repo_summary_result(target)
    norm = CC.normalize_result(res)
    return CC.render_result(norm, as_json), norm["exit_code"]


def _resolve_setup_slot(preset: str, flags: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    try:
        return zhiyi_models.build_slot({"preset": preset, "model": flags.get("model"), "url": flags.get("url")}), ""
    except ValueError as exc:
        return None, str(exc)


def _apply_setup_config(preset: str, flags: dict[str, Any], as_json: bool) -> tuple[str, int]:
    slot, err = _resolve_setup_slot(preset, flags)
    if slot is None:
        res = {"command": "setup", "passed": False, "exit_code": 2, "owner": "ENV",
               "errors": [{"code": "INVALID_PRESET", "message": err}], "next": "zhiyi models"}
        return CC.render_result(res, as_json), 2
    gate_on = flags.get("gate", "on") != "off"
    cfg_path = Path(flags["config"]).expanduser().resolve() if flags.get("config") else zhiyi_models.target_config_path()
    roles = list(zhiyi_models.ALL_ROLES if gate_on else zhiyi_models.ROLES)
    if flags.get("dry_run"):
        lines = [f"  [DRY-RUN] Would write {cfg_path}", f"  Roles: {', '.join(roles)} -> {preset}"]
        return CF.format_dry_run_plan("setup", preset, lines, f"zhiyi setup --preset {preset}", as_json), 0
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    zhiyi_models.write_slots(cfg_path, dict.fromkeys(roles, slot))
    if flags.get("lang"):
        zhiyi_config.set_lang(str(flags["lang"]), target_path=cfg_path)
    data_dir = zhiyi_config.ensure_data_dir(cfg_path)
    res = CF.build_setup_result(preset, str(cfg_path), roles, gate_on, bool(zhiyi_doctor.run_doctor().get("ok")))
    if data_dir is not None:
        res["lines"].insert(1, f"  Data dir    : {data_dir} (created)")
    return CC.render_result(res, as_json), 0


def _join_or_none(items: list[str], sep: str = ", ") -> str:
    return sep.join(items) if items else "none"


def run_setup_command(parsed: dict[str, Any]) -> tuple[str, int]:
    flags = parsed.get("flags", {})
    as_json = bool(flags.get("json"))
    preset = str(flags.get("preset", ""))
    if preset:
        return _apply_setup_config(preset, flags, as_json)
    env = _detect_env()
    rec = "ollama" if (env["gpus"] or env["local_ports"]) else "claude-cli"
    lines = [
        f"  Detected CLIs  : {_join_or_none(env['cli_tools'])}",
        f"  Detected GPUs  : {_join_or_none(env['gpus'], ' | ')}",
        f"  Local endpoints: {_join_or_none(env['local_ports'])}",
        "  Path A (local AI) : connect local GPU/endpoint + optional cloud fallback",
        "  Path B (cloud)    : all roles on one provider (claude-cli | gemini-cli | codex-cli | deepseek)",
        "  Overall Auditor (`gate`): checks whole map (`gate map`) & cross-file diff (`gate diff`) with a cold read-only model.",
    ]
    res = {"command": "setup", "passed": True, "exit_code": 0, "llm": "zero-LLM",
           "headline": "Setup guide (pass `--preset <name> --gate on|off` to write zhiyi.toml)",
           "lines": lines, "next": f"zhiyi setup --preset {rec} --gate on"}
    return CC.render_result(res, as_json), 0


def _exec_gear_streaming(cmd_name: str, unit_dir: Path) -> tuple[int, str]:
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
    return proc.returncode, "\n".join(captured)


def _execute_gear_plan(unit_dir: Path, unit_rel: str, plan: dict[str, Any], as_json: bool) -> tuple[str, int]:
    lines: list[str] = []
    for step in plan["steps"]:
        cmd_name = step["command"]
        if step["action"] == "skip":
            lines.append(f"  ✓ {cmd_name:<14} [{step['llm']:<13}] -> skip (already passed)")
            continue
        code, output = _exec_gear_streaming(cmd_name, unit_dir)
        sig = CF.extract_gear_signal(output)
        if code != 0 or sig["human_decision"]:
            brief = CV.summarize_subcmd_output(output, "")
            res = CF.build_gear_block_result(unit_rel, cmd_name, step["llm"], brief, sig["human_decision"], sig["next_line"], lines)
            return CC.render_result(res, as_json), 1
        lines.append(f"  ✓ {cmd_name:<14} [{step['llm']:<13}] -> passed")
    headline = f"Paused before `{plan['paused_before']}`" if plan["paused_before"] else "All planned gears passed"
    res = {"command": "run", "target": unit_rel, "passed": True, "exit_code": 0, "llm": "mixed",
           "headline": headline, "lines": lines, "next": plan["next_cmd"]}
    return CC.render_result(res, as_json), 0


def _format_plan_lines(steps: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for s in steps:
        note = "  <-- pause" if s["pause"] else ""
        out.append(f"    {_stage_glyph(s['status'])} {s['command']:<14} [{s['llm']:<13}] -> {s['action']}{note}")
    return out


def _resolve_unit_dir(pos: list[str]) -> tuple[Path | None, dict[str, Any] | None]:
    if not pos:
        return None, {"command": "run", "passed": False, "exit_code": 2, "owner": "ENV",
                      "errors": [{"code": "MISSING_ARG", "message": "Expected <unit_dir>, e.g. `zhiyi run units/scope_core`"}],
                      "next": "zhiyi status ."}
    unit_dir = Path(pos[0]).resolve()
    if not unit_dir.is_dir():
        return None, {"command": "run", "target": pos[0], "passed": False, "exit_code": 2, "owner": "ENV",
                      "errors": [{"code": "PATH_NOT_FOUND", "message": f"Unit directory not found: {unit_dir}"}]}
    return unit_dir, None


def run_gear_plan_command(parsed: dict[str, Any]) -> tuple[str, int]:
    flags = parsed.get("flags", {})
    as_json = bool(flags.get("json"))
    unit_dir, err_res = _resolve_unit_dir(parsed.get("positionals", []))
    if err_res is not None:
        return CC.render_result(err_res, as_json), 2
    assert unit_dir is not None
    repo = unit_dir.parent.parent
    unit_rel = str(unit_dir.relative_to(repo))
    prod = status_io._scan_product(repo)
    unit_obj = next((u for u in prod.get("units", []) if u["name"] == unit_dir.name), {})
    plan = CS.plan_gear_run(unit_rel, unit_obj.get("stages", []), str(flags.get("stop_after", "")))
    if flags.get("dry_run"):
        return CF.format_dry_run_plan("run", unit_rel, _format_plan_lines(plan["steps"]), plan["next_cmd"], as_json), 0
    return _execute_gear_plan(unit_dir, unit_rel, plan, as_json)


def _run_verify_step(label: str, cmd: list[str]) -> dict[str, Any]:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return {"label": label, "ok": proc.returncode == 0, "brief": CV.summarize_subcmd_output(proc.stdout, proc.stderr)}


def _verify_dry_run_lines(target_arg: str, no_llm: bool, stamp: bool) -> list[str]:
    gate_state = "SKIPPED (--no-llm)" if no_llm else "READY"
    lines = [
        f"  [DRY-RUN] Would run against {target_arg}:",
        "    Step 1 [zero-LLM] scope check",
        "    Step 2 [zero-LLM] check-repo (complexity_ratchet, zhiyienv, zhiyilink)",
        "    Step 3 [zero-LLM] audit-product (cross-unit contracts & E2E coverage)",
        f"    Step 4 [LLM:gate] gate diff -> {gate_state}",
    ]
    if stamp:
        lines.append("    Step 5 [zero-LLM] product-review stamp -> ENABLED")
    return lines


def run_verify_command(parsed: dict[str, Any]) -> tuple[str, int]:
    flags = parsed.get("flags", {})
    as_json, no_llm, stamp = bool(flags.get("json")), bool(flags.get("no_llm")), bool(flags.get("stamp"))
    pos = parsed.get("positionals", [])
    target_arg = pos[0] if pos else "."
    repo = Path(target_arg).resolve()
    if flags.get("dry_run"):
        next_cmd = f"zhiyi verify {target_arg} --no-llm" if no_llm else f"zhiyi verify {target_arg}"
        return CF.format_dry_run_plan("verify", repo.name, _verify_dry_run_lines(target_arg, no_llm, stamp), next_cmd, as_json), 0
    base = [sys.executable, "-m", "zhiyi.cli.main"]
    specs = [("scope check", [*base, "scope", "check", "--repo", str(repo)]),
             ("check-repo", [*base, "check-repo", str(repo)]),
             ("audit-product", [*base, "audit-product", str(repo)])]
    step_results = [_run_verify_step(label, cmd) for label, cmd in specs]
    res = CF.build_verify_result(repo.name, target_arg, step_results, no_llm)
    return CC.render_result(res, as_json), res["exit_code"]


def render_gate_json(cmd: str, target: str, ok: bool, output: str, owner: str = "") -> tuple[str, int]:
    first = output.splitlines()[0] if output else ""
    errs = [] if ok else [{"code": "GATE_BLOCKED", "message": first or "Gate blocked"}]
    llm = "LLM" if cmd in ("audit", "build-unit") else "zero-LLM"
    code = 0 if ok else 1
    res = {"command": cmd, "target": target, "passed": ok, "exit_code": code, "owner": owner, "llm": llm, "headline": first, "errors": errs}
    return CC.render_result(res, as_json=True), code


_V2_HANDLERS = {"setup": run_setup_command, "run": run_gear_plan_command, "verify": run_verify_command}


def dispatch_v2(argv: list[str]) -> tuple[str, int] | None:
    if not argv or argv[0] not in _V2_HANDLERS:
        return None
    parsed = CC.parse_cli_argv(argv, list(V2_COMMANDS), VALUE_FLAGS)
    if parsed["action"] == "help":
        return f"Usage: zhiyi {parsed['command']} [args...] [--json]", 0
    if not parsed["ok"]:
        res = {"command": parsed["command"], "passed": False, "exit_code": 2, "owner": "ENV",
               "errors": [{"code": "USAGE_ERROR", "message": parsed["error"]}]}
        return CC.render_result(res, "--json" in argv), 2
    return _V2_HANDLERS[parsed["command"]](parsed)
