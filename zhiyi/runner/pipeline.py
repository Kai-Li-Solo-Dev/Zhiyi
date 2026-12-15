"""System Glue Layer 2 — Thin pipeline orchestration delegating to Layer 1 Core."""

import os
from typing import Any

from zhiyi.bridges import probe_all_bridges, run_zhiyienv, run_zhiyilink, run_zhiyimap
from zhiyi.core import (
    cli_registry_core,
    fact_envelope_core,
    kp_prep_design_core,
    policy_preset_core,
    report_verify_core,
    status_drift_core,
)
from zhiyi.lang import get_adapter, list_adapters
from zhiyi.runner._config_io import (
    FACTORY_TOML_TEMPLATE,
    detect_config_personal_paths,
    events_log_path,
    load_toml_config,
    load_unit_decisions,
    make_result,
    read_json_optional,
    render_factory_toml,
    run_custom_gates,
    safe_log_event,
)
from zhiyi.runner._config_mgr import resolve_effective_config
from zhiyi.runner._expansion_guard import collect_layer_metrics, evaluate_expansion_guard
from zhiyi.runner._verify_wiring import run_acceptance_gate, run_review_gate
from zhiyi.runner.cost_log import read_jsonl_events
from zhiyi.sandbox.backend import probe_sandbox_backend

_BRIDGE_ALIASES: dict[str, str] = {
    "map": "zhiyimap", "zhiyimap": "zhiyimap",
    "link": "zhiyilink", "zhiyilink": "zhiyilink",
    "env": "zhiyienv", "zhiyienv": "zhiyienv",
}


def run_init(
    repo_root: str,
    preset: str = "guided",
    default_lang: str = "python",
    force: bool = False,
) -> dict[str, Any]:
    """Initialize zhiyi.toml, .zhiyi/, and units/ in repo_root."""
    try:
        policy = policy_preset_core.resolve_policy(preset)
        adapter = get_adapter(default_lang)
    except (TypeError, ValueError) as exc:
        return make_result("init", cli_registry_core.EXIT_USAGE_ERROR, str(exc), {})
    root = os.path.abspath(repo_root)
    cfg_path = os.path.join(root, "zhiyi.toml")
    if os.path.exists(cfg_path) and not force:
        return make_result(
            "init", cli_registry_core.EXIT_USAGE_ERROR,
            "zhiyi.toml already exists (pass force=True to overwrite)",
            {"config_path": cfg_path},
        )
    try:
        os.makedirs(os.path.join(root, ".zhiyi"), exist_ok=True)
        os.makedirs(os.path.join(root, "units"), exist_ok=True)
        with open(cfg_path, "w", encoding="utf-8") as fh:
            fh.write(render_factory_toml(policy["preset"], adapter.lang))
    except OSError as exc:
        return make_result("init", cli_registry_core.EXIT_SYSTEM_ERROR, str(exc), {})
    return make_result(
        "init", cli_registry_core.EXIT_OK,
        f"Initialized Zhiyi vNext ({policy['preset']}, {adapter.lang})",
        {
            "config_path": cfg_path, "preset": policy["preset"],
            "default_lang": adapter.lang,
            "invariants": list(policy_preset_core.NON_OVERRIDABLE_INVARIANTS),
        },
    )


def _collect_doctor_unchecked(
    bridges_probe: dict[str, dict[str, Any]],
    langs_probe: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    """Collect honest unchecked blind spots for missing bridges and toolchains."""
    spots: list[dict[str, str]] = []
    for name, info in sorted(bridges_probe.items()):
        if not info.get("installed"):
            spot = policy_preset_core.classify_tool_blind_spot(name, "missing")
            if spot["unchecked_entry"] is not None:
                spots.append(spot["unchecked_entry"])
    for lang_name, info in sorted(langs_probe.items()):
        if not info.get("available", True):
            spots.append({
                "item": f"lang:{lang_name}",
                "reason": f"toolchain for '{lang_name}' not installed on PATH",
            })
    return spots


def run_doctor(repo_root: str, strict: bool = False) -> dict[str, Any]:
    """Probe sandbox, 5 language adapters, 3 bridges, zhiyi.toml, and invariants."""
    sandbox = probe_sandbox_backend()
    langs = {name: get_adapter(name).probe_toolchain() for name in list_adapters()}
    bridges = probe_all_bridges()
    config, cfg_exists, cfg_err = load_toml_config(repo_root)
    personal_paths = detect_config_personal_paths(config)
    unchecked = _collect_doctor_unchecked(bridges, langs)
    code = (
        cli_registry_core.EXIT_SYSTEM_ERROR if cfg_err is not None
        else (cli_registry_core.EXIT_GATE_BLOCK if (strict and unchecked) else cli_registry_core.EXIT_OK)
    )
    summary = cfg_err or f"Doctor complete: sandbox={sandbox['backend']}, unchecked={len(unchecked)}"
    return make_result(
        "doctor", code, summary,
        {
            "sandbox": sandbox, "languages": langs, "bridges": bridges,
            "config": {"exists": cfg_exists, "valid": cfg_err is None, "error": cfg_err},
            "personal_path_findings": personal_paths,
            "invariants": list(policy_preset_core.NON_OVERRIDABLE_INVARIANTS),
            "unchecked": unchecked,
        },
    )


def run_check_prep(repo_root: str, unit: str) -> dict[str, Any]:
    """Evaluate KP1 readiness for units/<unit>/ via kp_prep_design_core."""
    if type(unit) is not str or not unit.strip():
        return make_result("check-prep", cli_registry_core.EXIT_USAGE_ERROR, "unit name is required", {})
    clean_unit = unit.strip()
    unit_dir = os.path.join(os.path.abspath(repo_root), "units", clean_unit)
    spec_path = os.path.join(unit_dir, "spec.md")
    if not os.path.isfile(spec_path):
        return make_result(
            "check-prep", cli_registry_core.EXIT_USAGE_ERROR,
            f"missing spec.md for unit '{clean_unit}'",
            {"unit": clean_unit, "spec_path": spec_path},
        )
    try:
        with open(spec_path, encoding="utf-8") as fh:
            spec_text = fh.read()
    except OSError as exc:
        return make_result("check-prep", cli_registry_core.EXIT_SYSTEM_ERROR, str(exc), {})
    acc_raw, acc_exists, acc_err = read_json_optional(os.path.join(unit_dir, "acceptance.json"))
    if acc_err is not None:
        return make_result("check-prep", cli_registry_core.EXIT_USAGE_ERROR, acc_err, {})
    decisions, dec_err = load_unit_decisions(repo_root, clean_unit)
    if dec_err is not None:
        return make_result("check-prep", cli_registry_core.EXIT_USAGE_ERROR, dec_err, {})
    acceptance = acc_raw if (acc_exists and isinstance(acc_raw, dict)) else {}
    prep = kp_prep_design_core.evaluate_kp1_prep(spec_text, acceptance, decisions)
    safe_log_event(repo_root, clean_unit, "check_prep", {
        "ready": prep["ready"], "blocking_reasons": prep["blocking_reasons"],
    })
    code = cli_registry_core.EXIT_OK if prep["ready"] else cli_registry_core.EXIT_GATE_BLOCK
    summary = f"KP1 prep {'ready' if prep['ready'] else 'blocked'} for '{clean_unit}'"
    return make_result("check-prep", code, summary, {"unit": clean_unit, "prep": prep})


def _run_selected_bridges(repo_root: str, only: str | None) -> list[dict[str, Any]]:
    """Run all three external bridges or a single selected bridge."""
    runners = (
        ("zhiyimap", lambda: run_zhiyimap(repo_root)),
        ("zhiyilink", lambda: run_zhiyilink(repo_root)),
        ("zhiyienv", lambda: run_zhiyienv(repo_root)),
    )
    target = _BRIDGE_ALIASES.get(only) if only is not None else None
    if only is not None and target is None:
        return []
    return [fn() for name, fn in runners if target is None or name == target]


def _extract_custom_gate_entries(config: dict[str, Any]) -> list[Any]:
    plugins = config.get("plugins", {})
    if not isinstance(plugins, dict):
        return []
    cg_block = plugins.get("custom_gates", {})
    if not isinstance(cg_block, dict):
        return []
    entries = cg_block.get("entries", [])
    return entries if isinstance(entries, list) else []


def _collect_verify_envelopes(
    repo_root: str, config: dict[str, Any], sandbox: dict[str, Any], only: str | None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    envelopes = _run_selected_bridges(repo_root, only)
    custom_envs, custom_checks = run_custom_gates(
        repo_root, _extract_custom_gate_entries(config), sandbox, only
    )
    envelopes.extend(custom_envs)
    if only in (None, "map"):
        envelopes.append(evaluate_expansion_guard(repo_root, config)[0])
    if only in (None, "review"):
        envelopes.append(run_review_gate(repo_root, config))
    runtime_checks: dict[str, Any] = {"custom_gate_checks": custom_checks}
    if only in (None, "acceptance"):
        acc_env, acc_check = run_acceptance_gate(repo_root, config, sandbox)
        envelopes.append(acc_env)
        if acc_check is not None:
            runtime_checks["acceptance_check"] = acc_check
    return (envelopes, runtime_checks)


def run_verify(repo_root: str, preset: str | None = None, only: str | None = None) -> dict[str, Any]:
    """Run bridges and custom gates, then delegate verdict to policy_preset_core."""
    eff = resolve_effective_config(repo_root)
    if not eff["ok"]:
        return make_result("verify", cli_registry_core.EXIT_SYSTEM_ERROR, eff["error"] or "config error", {})
    config = eff["config"]
    harness = config.get("harness", {}) if isinstance(config.get("harness"), dict) else {}
    gates_cfg = config.get("gates", {}) if isinstance(config.get("gates"), dict) else {}
    try:
        policy = policy_preset_core.resolve_policy(preset or str(harness.get("preset", "guided")), gates_cfg)
    except (TypeError, ValueError) as exc:
        return make_result("verify", cli_registry_core.EXIT_USAGE_ERROR, str(exc), {})
    sandbox = probe_sandbox_backend()
    envelopes, runtime_checks = _collect_verify_envelopes(repo_root, config, sandbox, only)
    if not envelopes:
        return make_result("verify", cli_registry_core.EXIT_USAGE_ERROR, f"unknown verify filter: {only}", {})
    merged = fact_envelope_core.merge_envelopes(envelopes)
    verdict = policy_preset_core.evaluate_gate_verdict(
        merged, policy, sandbox_status=sandbox["policy"], runtime_checks=runtime_checks,
    )
    safe_log_event(repo_root, "_repo", "verify", {
        "preset": policy["preset"], "status": verdict["status"], "exit_code": verdict["exit_code"],
    })
    return make_result(
        "verify", verdict["exit_code"], f"Verify {verdict['status']} ({policy['preset']})",
        {"policy": policy, "sandbox": sandbox, "merged_envelope": merged, "verdict": verdict},
    )


def _compute_unit_gates(unit_dir: str) -> dict[str, bool]:
    """Derive monotonic KP1-KP4 gate booleans from unit artifact presence."""
    kp1 = os.path.isfile(os.path.join(unit_dir, "spec.md"))
    kp2 = kp1 and os.path.isfile(os.path.join(unit_dir, "design.md"))
    kp3 = kp2 and os.path.isfile(os.path.join(unit_dir, "cases.json"))
    kp4 = kp3 and os.path.isfile(os.path.join(unit_dir, ".build_manifest.json"))
    return {
        "kp1_ready": kp1, "kp2_audited": kp2, "kp3_passed": kp3,
        "kp4_passed": kp4, "manifest_sealed": kp4, "halted": False,
    }


def run_status(repo_root: str, unit: str | None = None) -> dict[str, Any]:
    """Inspect units/ and .zhiyi/events.jsonl and build status envelopes."""
    units_dir = os.path.join(os.path.abspath(repo_root), "units")
    if unit is not None:
        unit_names = [unit.strip()]
    elif os.path.isdir(units_dir):
        unit_names = sorted(
            n for n in os.listdir(units_dir) if os.path.isdir(os.path.join(units_dir, n))
        )
    else:
        unit_names = []
    events = read_jsonl_events(events_log_path(repo_root))
    envelopes = {
        name: status_drift_core.build_status_envelope(name, _compute_unit_gates(os.path.join(units_dir, name)))
        for name in unit_names
    }
    return make_result(
        "status", cli_registry_core.EXIT_OK,
        f"Status collected for {len(envelopes)} unit(s)",
        {"units": envelopes, "event_count": len(events), "layer_metrics": collect_layer_metrics(repo_root)},
    )


def verify_and_record_auditor_report(
    repo_root: str,
    unit: str,
    report: dict[str, Any],
    source_files: dict[str, str],
    fact_envelope: dict[str, Any],
    decisions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Synchronously enforce report_verify_core and log outcome (fail-closed)."""
    verification = report_verify_core.verify_auditor_report(
        report, source_files, fact_envelope, decisions
    )
    safe_log_event(repo_root, unit, "auditor_report_verify", {
        "ok": verification["ok"], "summary": verification["summary"],
    })
    code = cli_registry_core.EXIT_OK if verification["ok"] else cli_registry_core.EXIT_GATE_BLOCK
    summary = (
        f"Auditor report verified for '{unit}'"
        if verification["ok"]
        else f"Auditor report rejected for '{unit}' ({verification['summary']['total_violations']} violations)"
    )
    return make_result("verify-auditor-report", code, summary, {"unit": unit, "verification": verification})


__all__ = [
    "FACTORY_TOML_TEMPLATE", "run_check_prep", "run_doctor", "run_init",
    "run_status", "run_verify", "verify_and_record_auditor_report",
]
