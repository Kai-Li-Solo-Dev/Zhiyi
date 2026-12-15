"""Extended CLI command handlers for setup, decide, design, audit, and build (Layer 2)."""

import hashlib
import json
import os
from typing import Any

from zhiyi.core import (
    cli_registry_core,
    complexity_core,
    decision_ledger_core,
    fact_envelope_core,
    kp_prep_design_core,
    role_access_core,
)
from zhiyi.lang.presets import resolve_lang_preset
from zhiyi.runner._config_io import (
    load_unit_decisions,
    make_result,
    safe_log_event,
    save_repo_decision,
)
from zhiyi.runner._config_mgr import resolve_effective_config
from zhiyi.runner._exam_runner import (
    resolve_unit_lang,
    resolve_unit_module_path,
    run_preset_build_checks,
    run_sandboxed_exam,
)
from zhiyi.runner.pipeline import run_doctor, run_init, verify_and_record_auditor_report


def _read_text(path: str) -> str | None:
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _read_json_strict(path: str) -> tuple[Any, str | None]:
    text = _read_text(path)
    if text is None:
        return (None, None)
    try:
        return (json.loads(text), None)
    except ValueError as exc:
        return (None, f"corrupted JSON at {path}: {exc}")


def run_setup(repo_root: str, force: bool = False) -> dict[str, Any]:
    """Bootstrap workspace directories, zhiyi.toml, and toolchain doctor."""
    root = os.path.abspath(repo_root)
    os.makedirs(os.path.join(root, ".zhiyi"), exist_ok=True)
    os.makedirs(os.path.join(root, "units"), exist_ok=True)
    init_res = run_init(repo_root=root, preset="guided", force=force)
    if not init_res["ok"] and not force and not os.path.isfile(os.path.join(root, "zhiyi.toml")):
        return init_res
    doc_res = run_doctor(repo_root=root)
    return make_result(
        "setup", doc_res["exit_code"], f"Setup complete ({doc_res['summary']})",
        {"init": init_res["data"], "doctor": doc_res["data"]},
    )


def run_decide(
    repo_root: str, decision_id: str, action: str, reason: str | None = None
) -> dict[str, Any]:
    """Record or update a human decision in the repo decision ledger via _config_io (fail-closed on corruption)."""
    root = os.path.abspath(repo_root)
    status = {"confirm": "confirmed", "reject": "rejected", "waive": "waived"}.get(action, action)
    fp = decision_ledger_core.compute_subject_fingerprint("repo", decision_id, reason or decision_id)
    entry = decision_ledger_core.normalize_decision_entry({
        "id": decision_id, "scope": "repo", "topic": reason or decision_id,
        "fingerprint": fp, "status": status, "resolution": reason or action, "actor": "human", "round": 1,
    })
    path, err = save_repo_decision(root, entry)
    if err is not None:
        return make_result("decide", cli_registry_core.EXIT_SYSTEM_ERROR, err, {"ledger_path": path})
    safe_log_event(root, "_repo", "decide", {"decision_id": decision_id, "status": status})
    return make_result(
        "decide", cli_registry_core.EXIT_OK, f"Recorded decision '{decision_id}' ({status})",
        {"decision": entry, "ledger_path": path},
    )


def run_design(repo_root: str, unit: str) -> dict[str, Any]:
    """Validate KP2a design.md, function_lock.json (fail-closed), spec IDs, and cases.json."""
    unit_dir = os.path.join(os.path.abspath(repo_root), "units", unit)
    if _read_text(os.path.join(unit_dir, "design.md")) is None:
        return make_result("design", cli_registry_core.EXIT_USAGE_ERROR, f"missing design.md for unit '{unit}'", {"unit": unit})
    spec_markers = kp_prep_design_core.parse_spec_markers(_read_text(os.path.join(unit_dir, "spec.md")) or "")
    lock_raw, lock_err = _read_json_strict(os.path.join(unit_dir, "function_lock.json"))
    cases_raw, cases_err = _read_json_strict(os.path.join(unit_dir, "cases.json"))
    if lock_err or not isinstance(lock_raw, list):
        lock_check: dict[str, Any] = {"valid": False, "errors": [lock_err or "missing_or_invalid_function_lock"]}
    else:
        lock_check = kp_prep_design_core.validate_function_list_lock(lock_raw)
    has_cases = cases_err is None and isinstance(cases_raw, dict) and isinstance(cases_raw.get("cases"), list)
    has_spec_ids = bool(spec_markers.get("spec_ids"))
    ok = bool(lock_check.get("valid")) and has_cases and has_spec_ids
    code = cli_registry_core.EXIT_OK if ok else cli_registry_core.EXIT_GATE_BLOCK
    safe_log_event(repo_root, unit, "design", {"ok": ok, "has_cases": has_cases, "has_spec_ids": has_spec_ids})
    return make_result(
        "design", code, f"KP2a design {'ready' if ok else 'blocked'} for '{unit}'",
        {"unit": unit, "spec_markers": spec_markers, "lock_check": lock_check, "has_cases": has_cases},
    )


def _collect_citation_sources(root: str, report: dict[str, Any]) -> dict[str, str]:
    sources: dict[str, str] = {}
    items = list(report.get("citations") or [])
    for key in ("rule_findings", "ai_findings"):
        for finding in report.get(key) or []:
            if isinstance(finding, dict):
                items.extend(finding.get("citations") or [])
    for cite in items:
        src_rel = cite.get("source") if isinstance(cite, dict) else None
        if isinstance(src_rel, str) and src_rel:
            full = os.path.abspath(os.path.join(root, src_rel))
            if full.startswith(root) and os.path.isfile(full):
                text = _read_text(full)
                if text is not None:
                    sources[src_rel] = text
    return sources


def run_audit(repo_root: str, unit: str | None = None, mode: str = "unit") -> dict[str, Any]:
    """Verify an auditor JSON report synchronously with real cited source texts."""
    root = os.path.abspath(repo_root)
    target = unit or "_repo"
    paths = [
        os.path.join(root, "units", target, "audit_report.json"),
        os.path.join(root, ".zhiyi", "reports", f"{target}_audit.json"),
    ]
    report, rep_err = next(
        ((r, e) for p in paths if os.path.isfile(p) for r, e in [_read_json_strict(p)]),
        (None, None),
    )
    if rep_err or not isinstance(report, dict):
        return make_result(
            "audit", cli_registry_core.EXIT_USAGE_ERROR,
            rep_err or f"missing auditor report JSON for '{target}'", {"unit": target, "mode": mode},
        )
    reconciled, ledger_err = load_unit_decisions(root, target)
    if ledger_err is not None:
        return make_result("audit", cli_registry_core.EXIT_SYSTEM_ERROR, ledger_err, {})
    sources = _collect_citation_sources(root, report)
    env = fact_envelope_core.normalize_envelope("audit_cli", "1.0.0", [mode], [], [])
    return verify_and_record_auditor_report(root, target, report, sources, env, reconciled)


def _sha_file(path: str) -> str:
    if not os.path.isfile(path):
        return ""
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _build_manifest_dict(
    unit: str, rel_mod: str, mod_path: str, unit_dir: str, cx: dict[str, Any], passed: int, total: int
) -> dict[str, Any]:
    fns = cx.get("functions", [])
    return {
        "unit": unit, "shipped_path": rel_mod, "shipped_sha256": _sha_file(mod_path),
        "spec_sha256": _sha_file(os.path.join(unit_dir, "spec.md")),
        "design_sha256": _sha_file(os.path.join(unit_dir, "design.md")),
        "cases_sha256": _sha_file(os.path.join(unit_dir, "cases.json")),
        "tests_passed": passed, "tests_total": total,
        "max_cc": max((f["cc"] for f in fns), default=0),
        "max_nesting": max((f["nesting"] for f in fns), default=0),
        "max_non_empty_lines": max((f.get("lines", f.get("non_empty_lines", 0)) for f in fns), default=0),
    }


def _run_python_build(
    root: str, unit: str, rel_mod: str, mod_path: str, unit_dir: str, cases_path: str
) -> dict[str, Any]:
    """Run Python cases.json + AST complexity exam and seal .build_manifest.json."""
    src = _read_text(mod_path)
    cases_doc, c_err = _read_json_strict(cases_path)
    if src is None or c_err or not isinstance(cases_doc, dict):
        return make_result(
            "build", cli_registry_core.EXIT_USAGE_ERROR,
            c_err or f"missing module or cases.json for '{unit}'", {"unit": unit},
        )
    cx = complexity_core.analyze_code("python", src)
    passed, total, failures = run_sandboxed_exam(root, mod_path, cases_path)
    if not cx["passed"] or failures or total == 0:
        return make_result(
            "build", cli_registry_core.EXIT_GATE_BLOCK, f"build exam blocked '{unit}' ({passed}/{total})",
            {"unit": unit, "complexity": cx, "tests_passed": passed, "tests_total": total, "failures": failures},
        )
    manifest = _build_manifest_dict(unit, rel_mod, mod_path, unit_dir, cx, passed, total)
    os.makedirs(unit_dir, exist_ok=True)
    m_path = os.path.join(unit_dir, ".build_manifest.json")
    with open(m_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    safe_log_event(root, unit, "build", {"shipped_sha256": manifest["shipped_sha256"], "tests_passed": passed, "tests_total": total})
    return make_result("build", cli_registry_core.EXIT_OK, f"Sealed build manifest for '{unit}' ({passed}/{total})", {"manifest": manifest, "manifest_path": m_path})


def _check_preset_complexity(
    unit: str, lang: str, mod_path: str
) -> tuple[dict[str, Any], list[dict[str, str]], dict[str, Any] | None]:
    if lang not in complexity_core.DEFAULT_LIMITS:
        return ({"functions": []}, [{"item": f"complexity:{lang}", "reason": "no_complexity_provider"}], None)
    src = _read_text(mod_path)
    if src is None:
        return (
            {"functions": []}, [],
            make_result("build", cli_registry_core.EXIT_USAGE_ERROR, f"unreadable target module for '{unit}'", {"unit": unit, "lang": lang}),
        )
    cx = complexity_core.analyze_code(lang, src)
    if not cx["passed"]:
        return (
            cx, [],
            make_result("build", cli_registry_core.EXIT_GATE_BLOCK, f"preset complexity blocked '{unit}' ({lang})", {"unit": unit, "lang": lang, "complexity": cx}),
        )
    return (cx, [], None)


def _run_preset_build(
    root: str, unit: str, lang: str, rel_mod: str, mod_path: str, unit_dir: str, cfg: dict[str, Any]
) -> dict[str, Any]:
    """Run declarative preset check_cmd/test_cmd inside sandbox and seal .build_manifest.json on pass."""
    if not os.path.isfile(mod_path):
        return make_result("build", cli_registry_core.EXIT_USAGE_ERROR, f"missing target module for '{unit}'", {"unit": unit, "lang": lang})
    try:
        preset = resolve_lang_preset(lang, cfg)
    except ValueError as exc:
        return make_result("build", cli_registry_core.EXIT_USAGE_ERROR, str(exc), {"unit": unit, "lang": lang})
    res = run_preset_build_checks(root, preset, rel_mod)
    if res["status"] == "unchecked":
        return make_result(
            "build", cli_registry_core.EXIT_GATE_BLOCK, f"build unchecked for '{unit}' ({lang})",
            {"unit": unit, "lang": lang, "status": "unchecked", "unchecked": res["unchecked"]},
        )
    if not res["ok"]:
        return make_result(
            "build", cli_registry_core.EXIT_GATE_BLOCK, f"preset build failed for '{unit}' ({lang})",
            {"unit": unit, "lang": lang, "failures": res["failures"], "check": res["check"], "test": res["test"]},
        )
    cx, unchecked_cx, cx_err = _check_preset_complexity(unit, lang, mod_path)
    if cx_err is not None:
        return cx_err
    manifest = _build_manifest_dict(unit, rel_mod, mod_path, unit_dir, cx, 1, 1)
    manifest["lang"] = lang
    if unchecked_cx:
        manifest["unchecked"] = unchecked_cx
    os.makedirs(unit_dir, exist_ok=True)
    m_path = os.path.join(unit_dir, ".build_manifest.json")
    with open(m_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    safe_log_event(root, unit, "build", {"shipped_sha256": manifest["shipped_sha256"], "lang": lang, "tests_passed": 1, "tests_total": 1})
    return make_result("build", cli_registry_core.EXIT_OK, f"Sealed preset build manifest for '{unit}' ({lang})", {"manifest": manifest, "manifest_path": m_path, "unchecked": unchecked_cx})


def run_build(repo_root: str, unit: str, dry_run: bool = False) -> dict[str, Any]:
    """Run sandboxed KP3/KP4 exam (Python cases.json or declarative language preset) and seal manifest."""
    root = os.path.abspath(repo_root)
    boundary = role_access_core.validate_dispatch_boundary(
        "code_builder", {"prompt_fn": "contract", "upstream_signatures": "sigs"}
    )
    if not boundary["allowed"]:
        return make_result("build", cli_registry_core.EXIT_GATE_BLOCK, f"builder boundary rejected for '{unit}'", {"boundary": boundary})
    rel_mod, mod_path, path_err = resolve_unit_module_path(root, unit)
    if path_err is not None:
        return make_result("build", cli_registry_core.EXIT_USAGE_ERROR, path_err, {"unit": unit})
    if dry_run:
        return make_result(
            "build", cli_registry_core.EXIT_OK, f"KP3 dry-run ready for '{unit}'",
            {"unit": unit, "dry_run": True, "module_path": rel_mod, "module_exists": os.path.isfile(mod_path)},
        )
    cfg_res = resolve_effective_config(root)
    if not cfg_res["ok"]:
        return make_result("build", cli_registry_core.EXIT_SYSTEM_ERROR, cfg_res["error"] or "invalid config", {"unit": unit})
    lang = resolve_unit_lang(root, unit, cfg_res["config"], rel_mod=rel_mod)
    unit_dir = os.path.join(root, "units", unit)
    cases_path = os.path.join(unit_dir, "cases.json")
    if lang == "python" and os.path.isfile(cases_path):
        return _run_python_build(root, unit, rel_mod, mod_path, unit_dir, cases_path)
    return _run_preset_build(root, unit, lang, rel_mod, mod_path, unit_dir, cfg_res["config"])
