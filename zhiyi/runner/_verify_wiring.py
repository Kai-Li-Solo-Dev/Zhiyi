"""KP4 deterministic review (link_review_core) and acceptance (kp_exam_attrib_core) wiring (Layer 2)."""

import hashlib
import json
import os
import shlex
from typing import Any

from zhiyi.core import (
    fact_envelope_core,
    kp_exam_attrib_core,
    kp_prep_design_core,
    link_review_core,
)
from zhiyi.runner._exam_runner import resolve_unit_module_path
from zhiyi.sandbox.runner import SandboxError, exec_step


def _sha256_file(path: str) -> str:
    if not os.path.isfile(path):
        return ""
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _read_json(path: str) -> tuple[Any, str | None]:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh), None
    except (OSError, json.JSONDecodeError) as exc:
        return None, str(exc)


def _read_text(path: str) -> str:
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def _collect_unit_hashes(unit_dir: str, mod_path: str) -> dict[str, str]:
    pairs = (
        ("shipped_sha256", mod_path),
        ("spec_sha256", os.path.join(unit_dir, "spec.md")),
        ("design_sha256", os.path.join(unit_dir, "design.md")),
        ("cases_sha256", os.path.join(unit_dir, "cases.json")),
    )
    return {k: digest for k, p in pairs if (digest := _sha256_file(p))}


def _review_one_unit(root: str, unit: str, src_root: str, map_text: str) -> dict[str, Any]:
    unit_dir = os.path.join(root, "units", unit)
    manifest_path = os.path.join(unit_dir, ".build_manifest.json")
    has_manifest = os.path.isfile(manifest_path)
    manifest, m_err = _read_json(manifest_path) if has_manifest else (None, None)
    rel_mod, mod_path, _ = resolve_unit_module_path(root, unit)
    ext = os.path.splitext(rel_mod)[1] if rel_mod else ".py"
    unit_files = sorted(os.listdir(unit_dir)) if os.path.isdir(unit_dir) else []
    has_dup = bool(rel_mod and os.path.basename(rel_mod) in unit_files)
    needs_manifest = has_manifest or os.path.isfile(os.path.join(unit_dir, "cases.json")) or (bool(mod_path) and os.path.isfile(mod_path))
    if needs_manifest and m_err is None:
        actual = _collect_unit_hashes(unit_dir, mod_path) if mod_path else {}
        m_res = link_review_core.reconcile_manifest(unit, src_root, manifest, actual, has_dup, ext=ext or ".py")
    else:
        m_res = {"unit": unit, "status": "clean", "ok": True, "drifted_hashes": [], "path_mismatch": False, "has_duplicate_source": False}
    extras: list[dict[str, Any]] = []
    if map_text and f"`{unit}`" not in map_text:
        extras.append({"kind": "missing_doc_map_entry", "unit": unit, "path": "structure_map.md", "detail": {"doc_path": "structure_map.md"}})
    if m_err is not None:
        extras.append({"kind": "missing_manifest", "unit": unit, "path": f"units/{unit}/.build_manifest.json", "detail": {"error": m_err}})
    unchecked = [] if map_text else [{"item": f"structure_map:{unit}", "reason": "structure_map.md not found"}]
    return link_review_core.build_link_review_envelope(
        unit, src_root, {"ok": True, "unit": unit, "findings": []}, m_res, extra_findings=extras, unchecked_scope=unchecked
    )


def _make_rule_finding(logical_id: str, summary: str, evidence: dict[str, Any]) -> dict[str, Any]:
    return {"logical_id": logical_id, "summary": summary, "evidence": evidence, "confirmed_by": "rule"}


def run_review_gate(repo_root: str, config: dict[str, Any]) -> dict[str, Any]:
    """Reconcile all unit manifests and structure_map.md registration via link_review_core."""
    root = os.path.abspath(repo_root)
    units_dir = os.path.join(root, "units")
    if not os.path.isdir(units_dir):
        return fact_envelope_core.normalize_envelope("link_review_core", "1.0.0", ["review:no_units"], [], [])
    harness = config.get("harness", {}) if isinstance(config.get("harness"), dict) else {}
    src_root = str(harness.get("target_src_root", "src") or "src").strip()
    map_text = _read_text(os.path.join(root, "structure_map.md"))
    unit_names = sorted(
        n for n in os.listdir(units_dir)
        if os.path.isfile(os.path.join(units_dir, n, "spec.md"))
    )
    if not unit_names:
        return fact_envelope_core.normalize_envelope("link_review_core", "1.0.0", ["review:no_units"], [], [])
    checked: list[str] = []
    unchecked: list[dict[str, str]] = []
    findings: list[dict[str, Any]] = []
    for u in unit_names:
        env = _review_one_unit(root, u, src_root, map_text)
        checked.extend(env.get("checked_scope", []))
        unchecked.extend(env.get("unchecked_scope", []))
        findings.extend(env.get("findings", []))
    return fact_envelope_core.normalize_envelope("link_review_core", "1.0.0", checked, unchecked, findings)


def _run_acceptance_case(root: str, case: dict[str, Any], timeout_s: int) -> dict[str, Any]:
    cid = str(case.get("id", "unknown"))
    raw_cmd = case.get("command")
    if not isinstance(raw_cmd, str) or not raw_cmd.strip():
        return {"case_id": cid, "passed": False, "exit_code": 2, "stdout": "", "stderr": "empty_command"}
    try:
        argv = shlex.split(raw_cmd)
    except ValueError as exc:
        return {"case_id": cid, "passed": False, "exit_code": 2, "stdout": "", "stderr": f"invalid_command:{exc}"}
    try:
        step = exec_step(argv, cwd=root, timeout_s=timeout_s)
    except SandboxError as exc:
        return {"case_id": cid, "passed": False, "exit_code": 3, "stdout": "", "stderr": f"sandbox_error:{exc}"}
    rc = step.get("returncode", step.get("exit_code", 1))
    return {
        "case_id": cid, "passed": bool(step.get("ok")), "exit_code": int(rc),
        "stdout": str(step.get("stdout", ""))[:500], "stderr": str(step.get("stderr", ""))[:500],
    }


def _evaluate_unit_acceptance(
    root: str, unit: str, acc_path: str, timeout_s: int
) -> tuple[str, list[dict[str, Any]], str]:
    acc_doc, err = _read_json(acc_path)
    if err is not None or not isinstance(acc_doc, dict):
        finding = _make_rule_finding(
            f"kp4_acceptance:{unit}:invalid_json",
            f"Malformed acceptance.json for unit '{unit}': {err or 'not_object'}",
            {"unit": unit, "path": f"units/{unit}/acceptance.json"},
        )
        return (f"acceptance:{unit}", [finding], "")
    spec_text = _read_text(os.path.join(root, "units", unit, "spec.md"))
    spec_ids = kp_prep_design_core.parse_spec_markers(spec_text).get("spec_ids") or None
    raw_cases = acc_doc.get("cases") if isinstance(acc_doc.get("cases"), list) else []
    exec_results = [
        _run_acceptance_case(root, c, timeout_s)
        for c in raw_cases if isinstance(c, dict) and c.get("kind") == "executable"
    ]
    res = kp_exam_attrib_core.evaluate_kp4_acceptance(acc_doc, exec_results, valid_spec_ids=spec_ids)
    findings: list[dict[str, Any]] = []
    inv_viol = ""
    if not res["pr_proof_valid"]:
        contract = res.get("contract") if isinstance(res.get("contract"), dict) else {}
        if contract.get("paper_only"):
            inv_viol = f"paper_not_pr_proof: unit '{unit}' has paper-only acceptance contract"
        reasons = res.get("errors") or [f.get("case_id", "failed") for f in res.get("failures", [])]
        findings.append(_make_rule_finding(
            f"kp4_acceptance:{unit}:failed",
            f"KP4 acceptance failed for unit '{unit}': {', '.join(str(r) for r in reasons)}",
            {"unit": unit, "path": f"units/{unit}/acceptance.json", "outcome": res},
        ))
    return (f"acceptance:{unit}", findings, inv_viol)


def run_acceptance_gate(
    repo_root: str, config: dict[str, Any], sandbox: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Run all units/*/acceptance.json executable contracts inside Tier-1 sandbox."""
    root = os.path.abspath(repo_root)
    units_dir = os.path.join(root, "units")
    if not os.path.isdir(units_dir):
        return (fact_envelope_core.normalize_envelope("kp4_acceptance", "1.0.0", ["acceptance:none"], [], []), None)
    acc_units = sorted(
        (n, os.path.join(units_dir, n, "acceptance.json"))
        for n in os.listdir(units_dir)
        if os.path.isfile(os.path.join(units_dir, n, "acceptance.json"))
    )
    if not acc_units:
        return (fact_envelope_core.normalize_envelope("kp4_acceptance", "1.0.0", ["acceptance:none"], [], []), None)
    if not sandbox.get("allowed", False):
        finding = _make_rule_finding(
            "kp4_acceptance:sandbox_unavailable",
            "Tier-1 sandbox unavailable; refusing to execute acceptance.json unsandboxed.",
            {"sandbox": sandbox},
        )
        return (fact_envelope_core.normalize_envelope("kp4_acceptance", "1.0.0", [], [], [finding]), None)
    limits = config.get("limits", {}) if isinstance(config.get("limits"), dict) else {}
    timeout_s = int(limits.get("timeout_s", 30) or 30)
    checked: list[str] = []
    findings: list[dict[str, Any]] = []
    inv_viols: list[str] = []
    for unit, acc_path in acc_units:
        scope_item, unit_findings, inv_viol = _evaluate_unit_acceptance(root, unit, acc_path, timeout_s)
        checked.append(scope_item)
        findings.extend(unit_findings)
        if inv_viol:
            inv_viols.append(inv_viol)
    acc_check = {"allowed": False, "invariant_violation": "; ".join(inv_viols)} if inv_viols else None
    return (fact_envelope_core.normalize_envelope("kp4_acceptance", "1.0.0", checked, [], findings), acc_check)


__all__ = ["run_acceptance_gate", "run_review_gate"]
